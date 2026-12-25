{% macro raw_parquet(table_name) %}
    {%- if table_name in ['orders', 'ad_spend_daily', 'channels', 'channel_groups'] -%}
        read_csv_auto('../data/raw/{{ table_name }}.csv', header=true)
    {%- elif table_name in ['sessions', 'email_events'] -%}
        read_json_auto('../data/raw/{{ table_name }}.jsonl')
    {%- elif table_name == 'campaigns' -%}
        read_xlsx('../data/raw/campaigns.xlsx', header=true)
    {%- elif table_name == 'fx_rates' -%}
        read_json_auto('../data/raw/fx_rates.json')
    {%- else -%}
        read_parquet('../data/raw/{{ table_name }}.parquet')
    {%- endif -%}
{% endmacro %}
