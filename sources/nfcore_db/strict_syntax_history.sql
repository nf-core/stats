USE nf_core_stats_bot;

SELECT
    date::DATE as date,
    component_type,
    nextflow_version,
    total,
    parse_errors,
    errors_zero,
    errors_low,
    errors_high,
    warnings_zero,
    warnings_low,
    warnings_high,
    total_errors,
    total_warnings,
    prints_help_pass,
    prints_help_fail,
    workflow_output_pass,
    workflow_output_warn,
    workflow_output_error,
    errors_zero / nullif(total - parse_errors, 0)::float as errors_zero_pct,
    errors_low / nullif(total - parse_errors, 0)::float as errors_low_pct,
    errors_high / nullif(total - parse_errors, 0)::float as errors_high_pct,
    warnings_zero / nullif(total - parse_errors, 0)::float as warnings_zero_pct,
    warnings_low / nullif(total - parse_errors, 0)::float as warnings_low_pct,
    warnings_high / nullif(total - parse_errors, 0)::float as warnings_high_pct
FROM strict_syntax.strict_syntax_history
-- Rows from the pre-migration pipeline (#111) have no component_type.
WHERE component_type IS NOT NULL
ORDER BY date DESC, component_type;
