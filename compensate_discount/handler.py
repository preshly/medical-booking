"""
Discount quota rollback handler

Triggered by: Event - BOOKING_FAILED_EVENT (only when discount_was_reserved = True)

Emits: DISCOUNT_COMPENSATED_EVENT

Responsibilities:
    1. Decrement discount counter in DynamoDB to roll back the reservation, effectively refunding the slot that was reserved before the downstream failure.
    2. Publish event
"""


import os
import boto3
from shared import get_logger, log_event, build_event, now_ist, today_ist_date_str, DISCOUNT_COMPENSATED_EVENT

BOOKING_TABLE = os.getenv('BOOKING_TABLE', 'ClinicBookings')
QUOTA_TABLE = os.getenv('QUOTA_TABLE', 'DiscountQuota')

dynamo_db = boto3.resource('dynamodb', region_name=os.getenv('REGION', 'ap-south-1'))
event_bridge_client = boto3.client('events', region_name=os.getenv('REGION', 'ap-south-1'))
logger = get_logger('CompensateDiscount')


def lambda_handler(event, context):
    detail = event.get('detail', {})
    booking_id = detail.get('booking_id', 'unknown')
    log_event(logger, 'INFO', booking_id, 'compensate_discount', 'Processing request.', {'message': f'Processing request for {booking_id}'})
    if not detail.get('discount_was_reserved', False):
        log_event(logger, 'INFO', booking_id, 'compensate_discount', 'No discount was reserved for this booking, skipping compensation.')
        return

    booking = get_booking_record(booking_id)
    if booking and booking.get('discount_compensated', False):
        log_event(logger, 'INFO', booking_id, 'compensate_discount', 'Discount compensation already processed for this booking, skipping.')
        return

    today = today_ist_date_str()
    try:
        atomic_decrement_qouta(today)
    except Exception as e:
        log_event(logger, 'ERROR', booking_id, 'compensate_discount', 'Error decrementing discount quota in DynamoDB', {'error': str(e)})
        raise

    mark_compensated(booking_id)

    log_event(logger, 'INFO', booking_id, 'compensate_discount', 'Discount quota successfully compensated.', {'date': today})
    publish_event(DISCOUNT_COMPENSATED_EVENT, booking_id, {
        'quota_date': today,
        'status': 'DiscountCompensated',
    })


def get_booking_record(booking_id: str) -> dict:
    table = dynamo_db.Table(BOOKING_TABLE)
    response = table.get_item(Key={'booking_id': booking_id})
    return response.get('Item', {})


def atomic_decrement_qouta(date_ist: str) -> None:
    table = dynamo_db.Table(QUOTA_TABLE)
    table.update_item(
        Key={'date_ist': date_ist},
        UpdateExpression='SET used_count = if_not_exists(used_count, :zero) - :dec, updated_at = :now',
        ConditionExpression='attribute_exists(date_ist)',
        ExpressionAttributeValues={
            ':zero': 0,
            ':dec': 1,
            ':now': now_ist().isoformat(),
        }
    )


def mark_compensated(booking_id: str) -> None:
    table = dynamo_db.Table(BOOKING_TABLE)
    now = now_ist().isoformat()
    table.update_item(
        Key={'booking_id': booking_id},
        UpdateExpression=(
            'SET discount_compensated = :compensated, '
            '#st = :status, '
            'updated_at = :now, '
            'audit_trail = list_append(audit_trail, :trail)'
        ),
        ExpressionAttributeNames={'#st': 'status'},
        ExpressionAttributeValues={
            ':compensated': True,
            ':status': 'Compensated',
            ':now': now,
            ':trail': [{'step': 'compensate_discount', 'status': 'Compensated', 'timestamp': now}],
        }
    )


def publish_event(detail_type: str, booking_id: str, detail: dict) -> None:
    event = build_event(detail_type, booking_id, detail)
    event_bridge_client.put_events(Entries=[event])

