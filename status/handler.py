"""
Checks the status of the current booking.

Triggered by: Client - API Gateway
Emits: No event, json response
"""

import os
import boto3
from decimal import Decimal
from shared import get_logger, log_event, api_response

BOOKING_TABLE = os.getenv('BOOKING_TABLE', 'ClinicBookings')

dynamo_db = boto3.resource('dynamodb', region_name=os.getenv('REGION', 'us-east-1'))
logger = get_logger('Status')


def lambda_handler(event, context):
    path_parameters = event.get('pathParameters') or {}
    booking_id = path_parameters.get('booking_id')
    log_event(logger, 'INFO', booking_id, 'status_check', 'Processing request.', {'message': f'Processing request for {booking_id}'})
    if not booking_id or booking_id.startswith('__counter__'):
        return api_response(400, {'error': 'Booking id is required.'})

    table = dynamo_db.Table(BOOKING_TABLE)
    response = table.get_item(Key={'booking_id': booking_id})
    record = response.get('Item')

    if not record:
        log_event(logger, 'Info', booking_id, 'status_check', 'Status polled.', {'message': f'Booking not found with id: {booking_id}'})
        return api_response(404, {'error': 'Booking not found.'})

    payload = sanitize_record(record)
    log_event(logger, 'DEBUG', booking_id, 'status_check', 'Status polled.', {'current_status': payload.get('status')})

    return api_response(200, payload)


def sanitize_record(record: dict) -> dict:
    if isinstance(record, dict):
        return {k: sanitize_record(v) for k, v in record.items()}
    elif isinstance(record, list):
        return [sanitize_record(i) for i in record]
    elif isinstance(record, Decimal):
        return float(record)
    return record

