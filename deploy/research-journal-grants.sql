-- Create qe_shadow_writer and qe_shadow_reader as ordinary, non-owner LOGIN roles first.
GRANT USAGE ON SCHEMA research_shadow TO qe_shadow_writer, qe_shadow_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA research_shadow TO qe_shadow_writer, qe_shadow_reader;
GRANT INSERT (target,source,issued_at,cutoff,model,threshold) ON research_shadow.batches TO qe_shadow_writer;
GRANT INSERT ON research_shadow.forecasts, research_shadow.outcomes, research_shadow.maturities,
    research_shadow.challengers TO qe_shadow_writer;
GRANT INSERT (state,summary) ON research_shadow.runs TO qe_shadow_writer;
GRANT USAGE ON SEQUENCE research_shadow.runs_id_seq TO qe_shadow_writer;
