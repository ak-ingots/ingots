**Breaking:** a value of an INI file is read as it is written. A single `%` no
longer stops the run; `%%` is no longer read as `%`, and `%(NAME)s` is no
longer replaced: write `%` once and the value in full.
