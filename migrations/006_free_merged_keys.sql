-- A house that was joined into another gives up its key. Otherwise the remaining
-- house could never take over that address if it turns out to be the right one.
UPDATE properties SET match_key = match_key || '|merged ' || id WHERE merged_into IS NOT NULL;
