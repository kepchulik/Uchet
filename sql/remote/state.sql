CREATE TABLE uchet_dlgx.sync_meta (
    single boolean PRIMARY KEY DEFAULT true CHECK (single),
    pair_id uuid NOT NULL,
    marker uuid,
    previous_marker uuid,
    pending boolean NOT NULL DEFAULT false,
    format_version integer NOT NULL DEFAULT 1
);

REVOKE ALL ON uchet_dlgx.sync_meta FROM PUBLIC;
