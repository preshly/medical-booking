
# Medical Clinic Booking System

## 1. System Overview

Event-driven SAGA backend using AWS for choreography — Python, DynamoDB, EventBridge, API Gateway.

The system follows a **SAGA Choreography Pattern** in handling medical clinic bookings. The system is deployed on AWS using DynamoDB, EventBridge, API Gateway and Lambda. Each Lambda function acts as an independent participant in a Saga transaction. These Lambda functions listen to particular domain events and then publish new events that trigger the workflow. Compensations or rollbacks are also event-driven.

## 2. Architecture Diagram

![Architecture](architecture.png)

## 3. Event Flow

## How It Works

1. CLI posts patient + service selection to API Gateway
2. `ValidatePatientFunction` validates, writes to DynamoDB, fires `PatientValidated`
3. `CheckServicesFunction` computes a price, checks the R1 discount rule, fires `PricingCalculated`
4. `ReserveDiscountFunction` atomically checks R2 quota – reserves a slot or denies, fires `DiscountReserved` or `DiscountDenied`
5. `CreateBookingFunction` completes the record or fails. Failure triggers `CompensateDiscountFunction`.
6. CLI polls the booking status and displays real-time progress

No orchestrator. Each step reacts to the previous step's event.

### Scenario 1

- CLI send POST /bookings query
- ValidatePatientFunction validates the request, creates a record in the DynamoDB, send 202 status and booking id to the client and publishes PatientValidated
- CheckServicesFunction is invoked. It calculates the prices and publishes PricingCalculated.
- ReserveDiscountFunction is invoked. It reserves the discount if applicable and publishes DiscountReserved.
- CreateBookingFunction is invoked. It finalizes the booking and publishes BookingConfirmed.
- The client polls for status with the booking id received in regular interval of time. Finally receives Confirmed status.


### Scenario 2 (Quota exhausted)

- CLI send POST /bookings query
- ValidatePatientFunction validates the request, creates a record in the DynamoDB, send 202 status and booking id to the client and publishes PatientValidated
- CheckServicesFunction is invoked. It calculates the prices and publishes PricingCalculated.
- ReserveDiscountFunction is invoked. Since the discount quota is exhausted it publishes DiscountDenied.
- The client polls for status with the booking id received in regular interval of time. Finally receives DiscountDenied status.


### Scenario 2 (Booking Fails - compensation)

- CLI send POST /bookings query
- ValidatePatientFunction validates the request, creates a record in the DynamoDB, send 202 status and booking id to the client and publishes PatientValidated
- CheckServicesFunction is invoked. It calculates the prices and publishes PricingCalculated.
- ReserveDiscountFunction is invoked. It reserves the discount if applicable and publishes DiscountReserved.
- CreateBookingFunction is invoked. The booking fails so it publishes BookingFailed.
- CompensateDiscountFunction is invoked. It decrements the qouta and publishes DiscountCompensated.
- The client polls for status with the booking id received in regular interval of time. Finally receives Compensated status.


## 4. Domain Events (Contract)

| Event Name | Emitted By | Consumed By |
|---|---|---|
| `PatientValidated` | ValidatePatientFunction | CheckServicesFunction |
| `PatientValidationFailed` | ValidatePatientFunction | — (client polls for status) |
| `PricingCalculated` | CheckServicesFunction | ReserveDiscountFunction |
| `PricingFailed` | CheckServicesFunction | — (client polls for status) |
| `DiscountReserved` | ReserveDiscountFunction | CreateBookingFunction |
| `DiscountDenied` | ReserveDiscountFunction | — (client polls for status) |
| `DiscountSkipped` | ReserveDiscountFunction | CreateBookingFunction |
| `BookingConfirmed` | CreateBookingFunction | — (client polls for status) |
| `BookingFailed` | CreateBookingFunction | CompensateDiscountFunction |
| `DiscountCompensated` | CompensateDiscountFunction | — (client polls for status) |

All events share:
- **Source**: `medical-clinic-booking`
- **booking_id**: top-level in `detail` for correlation

## 5. DynamoDB Schema

### Table: `BookingsTable`

### Table: `DiscountQuotaTable`

## 6. Assumptions

1. **Region**: All resources are deployed to `ap-south-1` (Mumbai).
2. **Quota granularity**: The quota is set daily, but it is system-wide, not a per-user quota. It is implicit due to midnight rollover for our key, which is simply a string representation of IST date.
3. **Idempotency**: `ValidatePatient` uses DynamoDB `ConditionExpression` (`attribute_not_exists`) for the `booking_id` attribute, guaranteeing that we cannot insert the same `booking_id`. Compensation uses a `discount_compensated` flag.
4. **Failure injection**: The `SIMULATE_BOOKING_FAILURE` environment variable on `CreateBooking` is the only way in which to trigger this Scenario. In production this is always `false`.
5. **Service catalogue**: Hardcoded in `shared.py`. In a real implementation, this would be a DynamoDB lookup or a config service with a cache. It’s hardcoded here to keep this a self-contained demo.
6. **CLI polling**: This CLI is polled every 1.5 seconds with a 30-second timeout. Polling is sufficient for a demo with "simulated real-time" fitting the specification.
7. **No auth**: API Gateway has no authorizer for simplicity. Production would add Cognito or API keys.

## 7. Dependencies

- Python 3.13+
- Python Liraries (CLI client only)
  - `requests`
  - `python-dotenv`
  - Execute the command to install the dependencies: `pip install -r ./cli_terminal/requirements.txt`
- AWS CLI, AWS SAM + credentials configured for `ap-south-1`


## 8. Deployment Guide

```bash
# 1. Validate the template
sam validate --template template.yaml
```

```bash
# 2. Deploy the stack
# Replace deployment-s3-bucket with S3 deployemnt bucket name
aws cloudformation package --template-file template.yaml --s3-bucket <deployment-s3-bucket> --s3-prefix MCBService --output-template-file package.yaml

# Replace Template parameter values
aws cloudformation deploy --stack-name medical-clinic-booking --template-file package.yaml --s3-bucket <deployment-s3-bucket> --capabilities CAPABILITY_NAMED_IAM --parameter-overrides Env=<Env> DailyQuotaLimit=<DailyQuotaLimit> SimulateBookingFailure=<SimulateBookingFailure>
```

## 9. Compensation Contract

| Step that fails | Event emitted | Compensation action | What gets rolled back |
|---|---|---|---|
| ValidatePatientFunction | PatientValidationFailed | None needed | Nothing was reserved |
| CheckServicesFunction | PricingFailed | None needed | Nothing was reserved |
| ReserveDiscountFunction (quota full) | DiscountDenied | None needed | Reservation was never made |
| CreateBookingFunction | BookingFailed | CompensateDiscountFunction runs | `DiscountQuotaTable.used_count` decremented by 1 |

The compensation is idempotent, meaning that the `discount_compensated` flag on the booking record guarantees that even if `CompensateDiscount` is executed multiple times (due to EventBridge retries), the quota is decremented once.


## 10. Terminal client testing

- Install the dependencies:
  - `pip install -r ./cli_terminal/requirements.txt`
- Create a .env file and add the following entry
  - API_BASE_URL=api-gateway-url/stage
  - e.g. API_BASE_URL=https://12ui584586.execute-api.ap-south-1.amazonaws.com/dev
- Run the terminal client
  - `python ./cli_terminal/book_client.py`

