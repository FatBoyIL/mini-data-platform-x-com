{# Read a Bronze Parquet file produced by scripts/generate_data.py #}
{% macro raw_parquet(name) -%}
    read_parquet('{{ var("raw_path") }}/{{ name }}.parquet')
{%- endmacro %}
