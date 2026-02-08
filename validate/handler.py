"""
Validates patient details handler.

Triggered by: Client - API Gateway

Emits: PATIENT_VALIDATED_EVENT | VALIDATION_FAILED_EVENT

Responsibilities:
    1. Parse and validate (name, gender, dob, selected_service_ids)
    2. Save in BookingRecord in Dynamo with status = Validating
    3. Publish event
    4. Return 202 with booking_id as response
"""

import os
import json
import boto3
from datetime import datetime
from shared import get_logger, log_event, build_event, generate_booking_id, now_ist, api_response, SERVICES_CATALOGUE, PATIENT_VALIDATED_EVENT, VALIDATION_FAILED_EVENT

BOOKING_TABLE = os.getenv('BOOKING_TABLE', 'ClinicBookings')

dynamo_db = boto3.resource('dynamodb', region_name=os.getenv('REGION', 'ap-south-1'))
event_bridge_client = boto3.client('events', region_name=os.getenv('REGION', 'ap-south-1'))
logger = get_logger('ValidatePatient')


def lambda_handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
    except json.JSONDecodeError:
        return api_response(400, {'error': 'Invalid JSON in request body.'})

    name = (body.get('name') or '').strip()
    gender = (body.get('gender') or '').strip()
    dob = (body.get('date_of_birth') or '').strip()
    selected_service_ids = body.get('selected_service_ids', [])

    booking_id = generate_booking_id()
    log_event(logger, 'INFO', booking_id, 'validate_patient', 'Processing request.', {'message': f'Processing request for {booking_id}'})
    validation_errors = validate_input(name, gender, dob, selected_service_ids)
    if validation_errors:
        log_event(logger, 'WARN', booking_id, 'validate_patient', 'Validation failed.', {'errors': validation_errors})
        publish_event(VALIDATION_FAILED_EVENT, booking_id, {
            'errors': validation_errors,
            'status': 'ValidationFailed',
        })
        return api_response(400, {
            'booking_id': booking_id,
            'errors': 'Validation Failed',
            'details': validation_errors
        })

    now = now_ist().isoformat()
    record = {
        'booking_id': booking_id,
        'status': 'Validated',
        'patient_name': name,
        'gender': gender,
        'date_of_birth': dob,
        'selected_service_ids': selected_service_ids,
        'created_at': now,
        'updated_at': now,
        'audit_trail': [{'step': 'validate_patient', 'status': 'Validated', 'timestamp': now}],
    }

    try:
        put_booking(record)
    except Exception as e:
        log_event(logger, 'ERROR', booking_id, 'validate_patient', 'Failed to save booking record.', {'error': str(e)})
        return api_response(500, {'error': 'Internal server error.'})

    publish_event(PATIENT_VALIDATED_EVENT, booking_id, {
        'status': 'Validated',
        'patient_name': name,
        'gender': gender,
        'date_of_birth': dob,
        'selected_service_ids': selected_service_ids,
    })

    log_event(logger, 'INFO', booking_id, 'validate_patient', 'Patient validated successfully.', {'patient_name': name, 'gender': gender, 'date_of_birth': dob, 'selected_service_ids': selected_service_ids})

    return api_response(202, {
        'booking_id': booking_id,
        'status': 'Validated',
        'message': f'Booking accepted and is under validation. Poll /bookings/{booking_id}/status for updates.'
    })


def validate_input(name, gender, dob, selected_service_ids) -> list:
    errors = []
    if not name:
        errors.append('Name is required.')
    if gender not in ('Male', 'Female'):
        errors.append('Gender must be either "Male" or "Female".')
    try:
        datetime.strptime(dob, '%Y-%m-%d')
    except (ValueError, TypeError):
        errors.append('Date of birth must be in YYYY-MM-DD format.')
    if not isinstance(selected_service_ids, list) or len(selected_service_ids) == 0:
        errors.append('Selected service IDs must be non-empty list.')
    else:
        if gender in SERVICES_CATALOGUE:
            valid_service_ids = {service['service_id'] for service in SERVICES_CATALOGUE[gender]}
            unknown_ids = [str(sid) for sid in selected_service_ids if sid not in valid_service_ids]
            if unknown_ids:
                errors.append(f'Unknown service IDs for gender {gender}: {", ".join(unknown_ids)}.')
    return errors

def put_booking(record: dict) -> None:
    table = dynamo_db.Table(BOOKING_TABLE)
    table.put_item(
        Item=record,
        ConditionExpression='attribute_not_exists(booking_id)'
    )


def publish_event(detail_type: str, booking_id: str, detail: dict) -> None:
    event = build_event(detail_type, booking_id, detail)
    event_bridge_client.put_events(Entries=[event])
