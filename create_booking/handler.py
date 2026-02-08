"""
Create Booking Handler

Triggered by: DISCOUNT_RESERVED_EVENT | DISCOUNT_SKIPPED_EVENT

Emits: BOOKING_CONFIRMED_EVENT | BOOKING_FAILED_EVENT

Responsibilities:
    1. Finalize booking record in DynamoDB (status -> Confirmed)
    2. Generated reference ID.
    3. Publish events

"""

import os
import uuid
import boto3
from decimal import Decimal

from shared import get_logger, log_event, build_event, now_ist, today_ist_date_str, BOOKING_CONFIRMED_EVENT, BOOKING_FAILED_EVENT

BOOKING_TABLE = os.getenv('BOOKING_TABLE', 'ClinicBookings')
SIMULATE_BOOKING_FAILURE = os.getenv('SIMULATE_BOOKING_FAILURE', 'false').lower() == 'true'

dynamo_db = boto3.resource('dynamodb', region_name=os.getenv('REGION', 'ap-south-1'))
event_bridge_client = boto3.client('events', region_name=os.getenv('REGION', 'ap-south-1'))
logger = get_logger('CreateBooking')


def lambda_handler(event, context):
    detail = event.get('detail', {})
    booking_id = detail.get('booking_id', 'unknown')
    log_event(logger, 'INFO', booking_id, 'create_booking', 'Processing request.', {'message': f'Processing request for {booking_id}'})
    final_price = detail.get('final_price', 0)
    discount_amount = detail.get('discount_amount', 0)
    status_from_previous_step = detail.get('status', '')

    discount_was_reserved = status_from_previous_step == 'DiscountReserved'

    if SIMULATE_BOOKING_FAILURE:
        log_event(logger, 'ERROR', booking_id, 'create_booking', '[SIMULATION] Booking service unavailable')
        update_booking_status(booking_id, 'BookingFailed')
        publish_event(
            BOOKING_FAILED_EVENT,
            booking_id,
            {
                'reason': 'Booking service unavailable (simulated failure)',
                'discount_was_reserved': discount_was_reserved,
                'status': 'BookingFailed',
            }
        )
        return

    reference_id = generate_reference_id()

    log_event(
        logger,
        'INFO',
        booking_id,
        'create_booking',
        'Booking confirmed',
        {
            'reference_id': reference_id,
            'final_price': final_price,
            'discount_amount': discount_amount,
        }
    )
    finalize_booking(booking_id, reference_id, final_price, discount_amount)
    publish_event(
        BOOKING_CONFIRMED_EVENT,
        booking_id,
        {
            'reference_id': reference_id,
            'final_price': final_price,
            'discount_amount': discount_amount,
            'status': 'Confirmed',
        }
    )


def generate_reference_id() -> str:
    return f'MCB-{today_ist_date_str()}-{uuid.uuid4().hex[:6].upper()}'


def finalize_booking(booking_id: str, reference_id: str, final_price: float, discount_amount: float) -> None:
    table = dynamo_db.Table(BOOKING_TABLE)
    now = now_ist().isoformat()

    # Convert float to Decimal for DynamoDB
    final_price_decimal = Decimal(str(final_price))
    discount_amount_decimal = Decimal(str(discount_amount))

    table.update_item(
        Key={'booking_id': booking_id},
        UpdateExpression=(
            'SET #st = :status, '
            'reference_id = :ref_id, '
            'final_price = :final_price, '
            'discount_amount = :discount_amount, '
            'confirmed_at = :now, '
            'updated_at = :now, '
            'audit_trail = list_append(audit_trail, :trail)'
        ),
        ExpressionAttributeNames={'#st': 'status'},
        ExpressionAttributeValues={
            ':status': 'Confirmed',
            ':ref_id': reference_id,
            ':final_price': final_price_decimal,
            ':discount_amount': discount_amount_decimal,
            ':now': now,
            ':trail': [{'step': 'create_booking', 'status': 'Confirmed', 'timestamp': now}],
        }
    )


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
            ':trail': [{'step': 'create_booking', 'status': status, 'timestamp': now}],
        }
    )


def publish_event(detail_type: str, booking_id: str, detail: dict) -> None:
    event = build_event(detail_type, booking_id, detail)
    event_bridge_client.put_events(Entries=[event])

