{{
    config(
        materialized='incremental',
        incremental_strategy='delete+insert',
        unique_key=['activity_date', 'campaign_id']
    )
}}

{{ marketing_daily_core() }}
