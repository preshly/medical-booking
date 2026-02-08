"""
Pricing and Discount Checks Handler

Triggered by: Event - PATIENT_VALIDATED_EVENT

Emits: PRICING_CALCULATED_EVENT | PRICING_FAILED_EVENT

Responsibilities:
    1. Lookup each service in catalogue and sum base prices
    2. Evaluate Rule R1: if (Female and birthday today) OR (base_price > 1000)
    3. Update DynamoDB booking record (status -> PricingDone | PricingFailed)
    4. Publish events

    Pricing event details: (base_price, discount_eligible, discount_amount))
"""

import os
import boto3
from decimal import Decimal
from shared import get_logger, log_event, build_event, now_ist, is_birthday_today, SERVICES_CATALOGUE, DISCOUNT_PERCENTAGE, PRICING_CALCULATED_EVENT, PRICING_FAILED_EVENT


BOOKING_TABLE = os.getenv('BOOKING_TABLE', 'ClinicBookings')

dynamo_db = boto3.resource('dynamodb', region_name=os.getenv('REGION', 'ap-south-1'))
event_bridge_client = boto3.client('events', region_name=os.getenv('REGION', 'ap-south-1'))
logger = get_logger('CheckServices')


def lambda_handler(event, context):

    detail = event.get('detail', {})
    booking_id = detail.get('booking_id', 'Unknown')
    log_event(logger, 'INFO', booking_id, 'check_services', 'Processing request.', {'message': f'Processing request for {booking_id}'})
    try:
        gender = detail['gender']
        dob = detail['date_of_birth']
        selected_service_ids = detail['selected_service_ids']
    except KeyError as e:
        log_event(logger, 'ERROR', booking_id, 'check_services', 'Missing required field in event', {'missing_field': str(e)})
        publish_event(PRICING_FAILED_EVENT, booking_id, {
            'error': f'Event missing required field: {str(e)}',
            'status': 'PricingFailed',
        })
        update_booking_status(booking_id, 'PricingFailed')
        return

    catalogue = {service['service_id']: service for service in SERVICES_CATALOGUE.get(gender, [])}
    line_items = []
    base_price = Decimal('0')

    for service_id in selected_service_ids:
        service = catalogue.get(service_id)
        if service is None:
            log_event(logger, 'WARN', booking_id, 'check_services', f'Service ID {service_id} not found in catalogue')
            continue
        service_price = Decimal(str(service['price']))
        line_items.append({'service_id': service_id, 'name': service['name'], 'price': service_price})
        base_price += service_price

    is_female_birthday = (gender == 'Female' and is_birthday_today(dob))
    is_high_value = base_price > Decimal('1000')
    discount_eligible = is_female_birthday or is_high_value

    discount_amount = Decimal('0')
    if discount_eligible:
        discount_amount = (base_price * Decimal(str(DISCOUNT_PERCENTAGE)) / Decimal('100')).quantize(Decimal('0.01'))

    final_price = (base_price - discount_amount).quantize(Decimal('0.01'))

    log_event(
        logger,
        'INFO',
        booking_id,
        'check_services',
        'Pricing calculated',
        {
        'base_price': float(base_price),
        'discount_eligible': discount_eligible,
        'reason': {
            'female_birthday': is_female_birthday,
            'high_value': is_high_value
        },
        'discount_amount': float(discount_amount),
        'final_price': float(final_price),
    })

    update_booking_pricing(booking_id, {
        'line_items': line_items,
        'base_price': base_price,
        'discount_eligible': discount_eligible,
        'discount_amount': discount_amount,
        'final_price': final_price,
    })

    # Convert line_items to float for EventBridge
    line_items_for_event = [
        {'service_id': item['service_id'], 'name': item['name'], 'price': float(item['price'])}
        for item in line_items
    ]

    publish_event(PRICING_CALCULATED_EVENT, booking_id, {
        'line_items': line_items_for_event,
        'base_price': float(base_price),
        'discount_eligible': discount_eligible,
        'discount_amount': float(discount_amount),
        'final_price': float(final_price),
        'status': 'PricingDone',
    })


def update_booking_pricing(booking_id: str, pricing_details: dict) -> None:
    table = dynamo_db.Table(BOOKING_TABLE)
    now = now_ist().isoformat()
    table.update_item(
        Key={'booking_id': booking_id},
        UpdateExpression=(
            'SET #st = :status, '
            'line_items = :li, '
            'base_price = :bp, '
            'discount_eligible = :de, '
            'discount_amount = :da, '
            'final_price = :fp, '
            'updated_at = :now, '
            'audit_trail = list_append(audit_trail, :trail)'
        ),
        ExpressionAttributeNames={'#st': 'status'},
        ExpressionAttributeValues={
            ':status': 'PricingDone',
            ':li': pricing_details['line_items'],
            ':bp': pricing_details['base_price'],
            ':de': pricing_details['discount_eligible'],
            ':da': pricing_details['discount_amount'],
            ':fp': pricing_details['final_price'],
            ':now': now,
            ':trail': [{'step': 'check_services', 'status': 'PricingDone', 'timestamp': now}],
        },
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
            ':trail': [{'step': 'check_services', 'status': status, 'timestamp': now}],
        }
    )


def publish_event(detail_type: str, booking_id: str, detail: dict) -> None:
    event = build_event(detail_type, booking_id, detail)
    event_bridge_client.put_events(Entries=[event])

