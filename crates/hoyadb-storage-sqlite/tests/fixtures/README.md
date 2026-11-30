# SQLCipher format compatibility fixture

## Implementation

`sqlcipher-4.19-format4.sqlite` is an 8192-byte synthetic database created on
2026-11-30 by SQLCipher `4.19.0 community`, SQLite `3.53.4`, through rusqlite at
Git revision `661107f6eb5d7477c61be1221744de3ad96c53e7` with default features
disabled and `bundled-sqlcipher` enabled. Its SHA256 is
`1a2174c0d199b4542b2a1cfccfd5476c82d8351ec99f9ad965803bc1444c54fc`.

The generator opened a new task-owned file and executed:

```sql
PRAGMA key = "x'4747474747474747474747474747474747474747474747474747474747474747'";
PRAGMA cipher_compatibility=4;
CREATE TABLE release_upgrade_probe(value TEXT NOT NULL);
INSERT INTO release_upgrade_probe VALUES ('format-4 compatibility');
```

It checked the actual cipher/SQLite versions before creating the table and
closed the connection before copying the file here. SQLCipher uses random salts,
so regenerating the same logical fixture produces different bytes and requires
an independently reviewed new digest. First-party synthetic fixture data is MIT.

## Rules

The repeated `0x47` key is public test data, never an application credential.
Tests copy this fixture to a new task-owned directory; they never modify the
retained fixture or use an application's existing database. The test verifies
opening old format-4 pages with the original key, wrong-key nonmutation and a
write/reopen cycle with the selected release engine.

## Required checks

```sh
cargo test -p hoyadb-storage-sqlite --lib encryption::tests:: --offline --locked
```

The engine-version regression must independently query the linked engine, not
infer its version from Cargo metadata. Full protected storage tests remain
required; this small fixture alone does not establish WAL, crash or platform
acceptance.

## Update this page when

Update when the fixture, generator profile, source pin, synthetic key or
compatibility assertions change. Preserve evidence of which old engine wrote it.
