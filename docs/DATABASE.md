# Database schema

Generated from `backend/app/models/tables.py`. Alembic owns changes: `backend/migrations`.

```mermaid
erDiagram
  organisations ||--o{ invitations : organisation_id
  organisations ||--o{ users : organisation_id
  users ||--o{ audit_events : user_id
  users ||--o{ conversations : user_id
  dataset_sources ||--o{ datasets : source_key
  users ||--o{ datasets : owner_id
  users ||--o{ landscapes : owner_id
  users ||--o{ reports : user_id
  organisations ||--o{ reports : organisation_id
  users ||--o{ resources : owner_id
  users ||--o{ user_sessions : user_id
  datasets ||--o{ environmental_records : dataset_id
  landscapes ||--o{ experiments : landscape_id
  users ||--o{ experiments : user_id
  organisations ||--o{ experiments : organisation_id
  datasets ||--o{ fire_records : dataset_id
  conversations ||--o{ messages : conversation_id
  users ||--o{ model_versions : owner_id
  datasets ||--o{ model_versions : dataset_id
  datasets ||--o{ processing_jobs : dataset_id
  users ||--o{ processing_jobs : user_id
  model_versions ||--o{ predictions : model_id
  landscapes ||--o{ predictions : landscape_id
  datasets ||--o{ predictions : dataset_id
  users ||--o{ predictions : user_id
  landscapes ||--o{ simulation_configurations : landscape_id
  predictions ||--o{ simulation_configurations : prediction_id
  users ||--o{ simulations : user_id
  simulation_configurations ||--o{ simulations : configuration_id
  simulations ||--o{ allocations : simulation_id
  simulations ||--o{ simulation_outputs : simulation_id
```

## dataset_sources

| Column | Type | Notes |
|---|---|---|
| key | String | primary key |
| name | String |  |
| provider | String |  |
| url | String |  |
| licence | Text |  |
| access | Text |  |
| coverage | Text |  |
| update_frequency | Text |  |
| variables | JSON |  |
| acquisition | String |  |

## organisations

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| name | String |  |
| owner_id | String | indexed |
| created_at | timestamp with time zone |  |

## invitations

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| organisation_id | String | references organisations.id, indexed |
| email | String | indexed |
| created_at | timestamp with time zone |  |

## users

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| firebase_uid | String | unique |
| email | String | unique |
| full_name | String |  |
| photo_url | Text | optional, a link or an uploaded picture as a data URL |
| job_title | String |  |
| institution | String |  |
| location | String |  |
| bio | Text |  |
| auth_provider | String |  |
| account_type | String |  |
| onboarded | Boolean |  |
| disabled | Boolean |  |
| organisation_id | String | references organisations.id, indexed, optional |
| created_at | timestamp with time zone |  |
| last_login_at | timestamp with time zone |  |

## audit_events

| Column | Type | Notes |
|---|---|---|
| id | Integer | primary key |
| user_id | String | references users.id, indexed, optional |
| action | String |  |
| target | String |  |
| detail | JSON |  |
| created_at | timestamp with time zone |  |

## conversations

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| user_id | String | references users.id, indexed |
| title | String |  |
| created_at | timestamp with time zone |  |

## datasets

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| owner_id | String | references users.id, indexed, optional |
| source_key | String | references dataset_sources.key, optional |
| name | String |  |
| provider | String |  |
| source_url | String |  |
| licence | Text |  |
| provenance | String |  |
| kind | String |  |
| file_format | String |  |
| raw_path | String |  |
| raw_sha256 | String |  |
| processed_path | String | optional |
| processed_sha256 | String | optional |
| status | String |  |
| row_count | Integer |  |
| variables | JSON |  |
| bounds | JSON | optional |
| start_date | Date | optional |
| end_date | Date | optional |
| quality | JSON | optional |
| created_at | timestamp with time zone |  |

## landscapes

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| owner_id | String | references users.id, indexed, optional |
| name | String |  |
| latitude | Double |  |
| longitude | Double |  |
| provenance | JSON |  |
| seed | Integer | optional |
| arrays | LargeBinary |  |
| created_at | timestamp with time zone |  |

## reports

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| user_id | String | references users.id, indexed, optional |
| organisation_id | String | references organisations.id, indexed, optional |
| title | String |  |
| subject | String |  |
| subject_id | String |  |
| markdown | Text |  |
| created_at | timestamp with time zone |  |

## resources

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| owner_id | String | references users.id, indexed, optional |
| name | String |  |
| kind | String |  |
| row | Integer |  |
| col | Integer |  |
| capacity | Integer |  |
| speed | Double |  |
| available | Boolean |  |

## user_sessions

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| user_id | String | references users.id, indexed |
| token_hash | String | unique |
| user_agent | String |  |
| created_at | timestamp with time zone |  |
| expires_at | timestamp with time zone |  |
| revoked_at | timestamp with time zone | optional |

## environmental_records

| Column | Type | Notes |
|---|---|---|
| id | Integer | primary key |
| dataset_id | String | references datasets.id, indexed |
| latitude | Double |  |
| longitude | Double |  |
| observed_on | Date | optional |
| temperature | Double | optional |
| relative_humidity | Double | optional |
| wind_speed | Double | optional |
| wind_direction | Double | optional |
| rainfall | Double | optional |
| vegetation_density | Double | optional |
| vegetation_type | String | optional |
| elevation | Double | optional |
| slope | Double | optional |
| fuel_moisture | Double | optional |

## experiments

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| user_id | String | references users.id, indexed, optional |
| organisation_id | String | references organisations.id, indexed, optional |
| landscape_id | String | references landscapes.id, indexed |
| name | String |  |
| notes | Text |  |
| configuration | JSON |  |
| results | JSON |  |
| engine_version | String |  |
| created_at | timestamp with time zone |  |

## fire_records

| Column | Type | Notes |
|---|---|---|
| id | Integer | primary key |
| dataset_id | String | references datasets.id, indexed |
| latitude | Double |  |
| longitude | Double |  |
| occurred_on | Date | indexed, optional |
| size_ha | Double | optional |
| attributes | JSON |  |

## messages

| Column | Type | Notes |
|---|---|---|
| id | Integer | primary key |
| conversation_id | String | references conversations.id, indexed |
| role | String |  |
| content | Text |  |
| evidence | JSON |  |
| engine | String |  |
| created_at | timestamp with time zone |  |

## model_versions

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| owner_id | String | references users.id, indexed, optional |
| dataset_id | String | references datasets.id, indexed |
| dataset_sha256 | String |  |
| name | String |  |
| version | Integer |  |
| algorithm | String |  |
| features | JSON |  |
| params | JSON |  |
| metrics | JSON |  |
| data_provenance | String |  |
| artifact_path | String |  |
| artifact_sha256 | String |  |
| created_at | timestamp with time zone |  |

## processing_jobs

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| run_id | String | indexed |
| user_id | String | references users.id, indexed, optional |
| dataset_id | String | references datasets.id, indexed, optional |
| position | Integer |  |
| stage | String |  |
| status | String |  |
| started_at | timestamp with time zone | optional |
| finished_at | timestamp with time zone | optional |
| input_ref | String |  |
| output_ref | String |  |
| warnings | JSON |  |
| error | Text | optional |
| details | JSON |  |
| created_at | timestamp with time zone |  |

## predictions

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| user_id | String | references users.id, indexed, optional |
| model_id | String | references model_versions.id, indexed |
| scope | String |  |
| landscape_id | String | references landscapes.id, indexed, optional |
| dataset_id | String | references datasets.id, indexed, optional |
| inputs | JSON |  |
| summary | JSON |  |
| result | JSON |  |
| created_at | timestamp with time zone |  |

## simulation_configurations

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| landscape_id | String | references landscapes.id, indexed |
| parameters | JSON |  |
| strategy | String |  |
| resources | JSON |  |
| prediction_id | String | references predictions.id, indexed, optional |

## simulations

| Column | Type | Notes |
|---|---|---|
| id | String | primary key |
| user_id | String | references users.id, indexed, optional |
| configuration_id | String | references simulation_configurations.id, indexed |
| name | String |  |
| seed | Integer |  |
| engine_version | String |  |
| metrics | JSON |  |
| created_at | timestamp with time zone |  |

## allocations

| Column | Type | Notes |
|---|---|---|
| id | Integer | primary key |
| simulation_id | String | references simulations.id, indexed |
| step | Integer |  |
| agent | String |  |
| zone | Integer |  |
| explanation | JSON |  |

## simulation_outputs

| Column | Type | Notes |
|---|---|---|
| simulation_id | String | primary key, references simulations.id |
| arrays | LargeBinary |  |
| series | JSON |  |
| agent_tracks | JSON |  |

## Commands

Run from `backend/`.

| Task | Command |
|---|---|
| Create or upgrade the schema | `python -m app.cli migrate` |
| Schema, bundled data and starter models | `python -m app.cli seed` (safe to repeat) |
| New migration after editing the tables | `python -m alembic revision --autogenerate -m "what changed"` |
| Undo the last migration | `python -m alembic downgrade -1` |

The server also applies pending migrations when it starts. Set `AUTO_MIGRATE=false` to run them yourself.

Coordinates are plain indexed columns, so PostGIS is not required. Add it when you need polygon queries over large areas.
