"""

Discount Reservation Handler

Triggered by: Event - PRICING_CALCULATED_EVENT

Emits: DISCOUNT_RESERVED_EVENT | DISCOUNT_DENIED_EVENT | DISCOUNT_SKIPPED_EVENT

Responsibilities:
    1. Increment discount counter in DynamoDB and either reserves a spot or denies the booking if the qouta is exhauted
    2. If the booking is not eligible for discount, skip the reservation step
    3. Publish events
    4. If later step, create_booking fails, the discount reservation can be rolled back by decrementing the counter

"""

import os
import boto3
from botocore.exceptions import ClientError
from shared import get_logger, log_event, build_event, now_ist, today_ist_date_str, DISCOUNT_RESERVED_EVENT, DISCOUNT_DENIED_EVENT, DISCOUNT_SKIPPED_EVENT

BOOKING_TABLE = os.getenv('BOOKING_TABLE', 'ClinicBookings')
QUOTA_TABLE = os.getenv('QUOTA_TABLE', 'DiscountQuota')
DAILY_QUOTA_LIMIT = int(os.getenv('DAILY_QUOTA_LIMIT', '100'))

dynamo_db = boto3.resource('dynamodb', region_name=os.getenv('REGION', 'ap-south-1'))
event_bridge_client = boto3.client('events', region_name=os.getenv('REGION', 'ap-south-1'))
logger = get_logger('ReserveDiscount')


def lambda_handler(event, context):
    detail = event.get('detail', {})
    booking_id = detail.get('booking_id', 'Unknown')
    log_event(logger, 'INFO', booking_id, 'reserve_discount', 'Processing request.', {'message': f'Processing request for {booking_id}'})
    discount_eligible = detail.get('discount_eligible', False)
    base_price = detail.get('base_price', 0)

    if not discount_eligible:
        log_event(logger, 'INFO', booking_id, 'reserve_discount', 'Booking not eligible for discount, skipping quota check')
        update_booking_status(booking_id, 'DiscountSkipped')
        publish_event(DISCOUNT_SKIPPED_EVENT, booking_id, {
            'final_price': base_price,
            'discount_amount': 0,
            'status': 'DiscountSkipped',
        })
        return

    final_price = detail.get('final_price', 0)
    discount_amount = detail.get('discount_amount', 0)
    today = today_ist_date_str()

    try:
        atomic_increment_qouta(today)
    except ClientError as e:
        if e.response['Error']['Code'] == 'ConditionalCheckFailedException':
            log_event(logger, 'WARN', booking_id, 'reserve_discount', 'Daily discount quota reached. Please try again tomorrow.', {'date': today, 'quota': DAILY_QUOTA_LIMIT})
            update_booking_status(booking_id, 'DiscountDenied')
            publish_event(DISCOUNT_DENIED_EVENT, booking_id, {
                'reason': 'Daily discount quota reached. Please try again tomorrow.',
                'quota_date': today,
                'quota_limit': DAILY_QUOTA_LIMIT,
                'status': 'DiscountDenied',
            })
            return
        log_event(logger, 'ERROR', booking_id, 'reserve_discount', 'Error incrementing discount qouta in DynamoDB', {'error': str(e)})
        raise

    log_event(logger, 'INFO', booking_id, 'reserve_discount', 'Discount slot reserved', {'date': today, 'discount_amount': discount_amount})

    update_booking_status(booking_id, 'DiscountReserved')
    publish_event(DISCOUNT_RESERVED_EVENT, booking_id, {
        'final_price': final_price,
        'discount_amount': discount_amount,
        'quota_date': today,
        'status': 'DiscountReserved',
    })


def atomic_increment_qouta(date_ist_str: str) -> None:
    qouta_table = dynamo_db.Table(QUOTA_TABLE)

    try:
        qouta_table.update_item(
            Key={'date_ist': date_ist_str},
            UpdateExpression='SET used_count = used_count + :inc, updated_at = :now',
            ConditionExpression='attribute_exists(date_ist) AND used_count < :quota',
            ExpressionAttributeValues={
                ':inc': 1,
                ':quota': DAILY_QUOTA_LIMIT,
                ':now': now_ist().isoformat(),
            }
        )
    except ClientError as e:
        if e.response['Error']['Code'] == 'ConditionalCheckFailedException':
            try:
                qouta_table.put_item(
                    Item={
                        'date_ist': date_ist_str,
                        'used_count': 1,
                        'updated_at': now_ist().isoformat(),
                    },
                    ConditionExpression='attribute_not_exists(date_ist)'
                )
            except ClientError as exc:
                if exc.response['Error']['Code'] == 'ConditionalCheckFailedException':
                    raise e
                raise exc
        else:
            raise


def update_booking_status(booking_id: str, status: str) -> None:
    table = dynamo_db.Table(BOOKING_TABLE)
    now = now_ist().isoformat()
    table.update_item(
        Key={'booking_id': booking_id},
        UpdateExpression='SET #st = :status, updated_at = :now, audit_trail = list_append(audit_trail, :trail)',
        ExpressionAttributeNames={'#st': 'status'},
        ExpressionAttributeValues={
            ':status': status,
            ':now': now,
            ':trail': [{'step': 'reserve_discount', 'status': status, 'timestamp': now}],
        }
    )


def publish_event(detail_type: str, booking_id: str, detail: dict) -> None:
    event = build_event(detail_type, booking_id, detail)
    event_bridge_client.put_events(Entries=[event])

