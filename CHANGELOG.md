## [3.2.0](https://github.com/alexhaller/ECL310_HA/compare/v3.1.5...v3.2.0) (2026-12-23)

### Features

* add a German translation ([#4](https://github.com/alexhaller/ECL310_HA/issues/4)) ([371afcd](https://github.com/alexhaller/ECL310_HA/commit/371afcd149ba9d17d1b7663420b971f1cc980101))

## [3.1.5](https://github.com/alexhaller/ECL310_HA/compare/v3.1.4...v3.1.5) (2026-12-20)

### Bug Fixes

* fail the poll when the controller refuses every register block ([47eb784](https://github.com/alexhaller/ECL310_HA/commit/47eb7846e3a507d5be375aa6c4be985bfe2f457e))
* read a register when testing the connection ([a064072](https://github.com/alexhaller/ECL310_HA/commit/a0640721732fe73aa94dc6fd4c0c03b69df59738))
* report unexpected errors of the connection test as unknown ([7bc3996](https://github.com/alexhaller/ECL310_HA/commit/7bc3996959a459b1c7ebfb449b93e709668b3ecc))
* serialize the polls and writes on the shared Modbus connection ([49e080d](https://github.com/alexhaller/ECL310_HA/commit/49e080d1986ef6e015df615c9499daeaeb91450f))
* update the operating mode status sensors with the adaptive poll ([e8d39a9](https://github.com/alexhaller/ECL310_HA/commit/e8d39a970ec59b1e24931e385cc52b6a0318b8dd))

## [3.1.4](https://github.com/alexhaller/ECL310_HA/compare/v3.1.3...v3.1.4) (2026-12-20)

### Bug Fixes

* reload the entry once after a reconfigure ([afe61ce](https://github.com/alexhaller/ECL310_HA/commit/afe61ce8c5fdbc59af84859c05a88217b634bdcd))

## [3.1.3](https://github.com/alexhaller/ECL310_HA/compare/v3.1.2...v3.1.3) (2026-11-27)

### Bug Fixes

* accept any host that connects in the config flow ([ae34824](https://github.com/alexhaller/ECL310_HA/commit/ae34824e9a6d94774abac7666a594b44b2d5ad3d))

## [3.1.2](https://github.com/alexhaller/ECL310_HA/compare/v3.1.1...v3.1.2) (2026-11-26)

### Bug Fixes

* ship the brand icon at the sizes hassfest accepts ([e1d10d8](https://github.com/alexhaller/ECL310_HA/commit/e1d10d8c22e25abb7b524e9c88b1f00d61b66ffa))

## [3.1.1](https://github.com/alexhaller/ECL310_HA/compare/v3.1.0...v3.1.1) (2026-11-24)

### Bug Fixes

* declare pymodbus as a requirement ([d49c6e1](https://github.com/alexhaller/ECL310_HA/commit/d49c6e15503ea67d9e6c7f2aabf2abc06168b33e))

## [3.1.0](https://github.com/alexhaller/ECL310_HA/compare/v3.0.1...v3.1.0) (2026-11-09)

### Features

* reconfigure, diagnostics and a sturdier Modbus layer ([85e89ca](https://github.com/alexhaller/ECL310_HA/commit/85e89ca8d1a05bf0b7d3901b11a11e56ecd1694f))

## [3.0.1](https://github.com/alexhaller/ECL310_HA/compare/v3.0.0...v3.0.1) (2026-11-09)

## [3.0.0](https://github.com/alexhaller/ECL310_HA/compare/v2.0.0...v3.0.0) (2026-11-07)

### ⚠ BREAKING CHANGES

* requires Home Assistant 2026.11.0 or later.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

### Features

* register the controller through the device-info API of HA 2026.11 ([92fc77a](https://github.com/alexhaller/ECL310_HA/commit/92fc77aa7192d88e8a9eca0c98999f7d21803811))

### Bug Fixes

* report why the ECL 310 rejected a write ([9640395](https://github.com/alexhaller/ECL310_HA/commit/96403956761ab6908d1c24066bb4cd79e7e12397))

## [2.0.0](https://github.com/alexhaller/ECL310_HA/compare/v1.3.4...v2.0.0) (2026-10-09)

### ⚠ BREAKING CHANGES

* requires Home Assistant 2026.9.0 or later.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

### Features

* build schemas with probatio and require Home Assistant 2026.9 ([c4d05c4](https://github.com/alexhaller/ECL310_HA/commit/c4d05c41ab84f8bf777c18373ceffc967d42b8b7))

## [1.3.4](https://github.com/alexhaller/ECL310_HA/compare/v1.3.3...v1.3.4) (2026-09-17)

### Bug Fixes

* use via_device_id for the Sonometer sub-device ([#1](https://github.com/alexhaller/ECL310_HA/issues/1)) ([9d8bc79](https://github.com/alexhaller/ECL310_HA/commit/9d8bc799fb5921c673a94aebdb6b7845704f24be))

## [1.3.3](https://github.com/alexhaller/ECL310_HA/compare/v1.3.2...v1.3.3) (2026-08-06)

## [1.3.2](https://github.com/alexhaller/ECL310_HA/compare/v1.3.1...v1.3.2) (2026-05-25)

### Bug Fixes

* apply HA conventions missed in initial implementation ([8fd1f45](https://github.com/alexhaller/ECL310_HA/commit/8fd1f45b4680784440ea5f4229a5d738b8d19de0))

## [1.3.1](https://github.com/alexhaller/ECL310_HA/compare/v1.3.0...v1.3.1) (2026-05-18)

### Bug Fixes

* lower heating comfort temperature minimum to 0 °C ([7d66323](https://github.com/alexhaller/ECL310_HA/commit/7d6632355011b518dafe2e96648dfe52273af943))

## [1.3.0](https://github.com/alexhaller/ECL310_HA/compare/v1.2.0...v1.3.0) (2026-05-17)

### Features

* adaptive dual-coordinator polling architecture ([97b85ac](https://github.com/alexhaller/ECL310_HA/commit/97b85ac6a099a3fa80b3e50e760cf54951d969a6))

## [1.2.0](https://github.com/alexhaller/ECL310_HA/compare/v1.1.3...v1.2.0) (2026-05-17)

### Features

* make Modbus polling interval configurable via options flow ([7a1877b](https://github.com/alexhaller/ECL310_HA/commit/7a1877b164a99f9475c93d11c5e6e7748aafec64))

## [1.1.3](https://github.com/alexhaller/ECL310_HA/compare/v1.1.2...v1.1.3) (2026-05-17)

### Bug Fixes

* filter out-of-range temperature register values as unavailable ([611956d](https://github.com/alexhaller/ECL310_HA/commit/611956d35cecc404de643d742ea9735bb486ba2a))

## [1.1.2](https://github.com/alexhaller/ECL310_HA/compare/v1.1.1...v1.1.2) (2026-05-16)

### Bug Fixes

* rename operating mode diagnostic sensors and show raw Modbus integer ([3f14fa6](https://github.com/alexhaller/ECL310_HA/commit/3f14fa680839449c6fdfb167091727e8d298945c))

## [1.1.1](https://github.com/alexhaller/ECL310_HA/compare/v1.1.0...v1.1.1) (2026-05-16)

### Bug Fixes

* set step to 0.1 and warm water max to 80 °C for number setpoints ([55c8aef](https://github.com/alexhaller/ECL310_HA/commit/55c8aef102f0afdd342b21852d9784ccd4b5087e))

## [1.1.0](https://github.com/alexhaller/ECL310_HA/compare/v1.0.4...v1.1.0) (2026-05-15)

### Features

* add diagnostic sensors for active heating and warm water operating mode ([4f5f25c](https://github.com/alexhaller/ECL310_HA/commit/4f5f25cc38380e185a722a255b869b587ca811af))

## [1.0.4](https://github.com/alexhaller/ECL310_HA/compare/v1.0.3...v1.0.4) (2026-05-15)

### Bug Fixes

* use lowercase snake_case keys for select entity translation states ([74e43d2](https://github.com/alexhaller/ECL310_HA/commit/74e43d2bc48e9ccba10b2bc90040f826b605fb16))

## [1.0.3](https://github.com/alexhaller/ECL310_HA/compare/v1.0.2...v1.0.3) (2026-05-15)

### Bug Fixes

* resolve entity issues found during live testing ([67659e4](https://github.com/alexhaller/ECL310_HA/commit/67659e4e1be8c67ade2249afaca736f5a7b1dd4b))

## [1.0.2](https://github.com/alexhaller/ECL310_HA/compare/v1.0.1...v1.0.2) (2026-05-14)

### Bug Fixes

* add @semantic-release/github to create GitHub releases ([8324e07](https://github.com/alexhaller/ECL310_HA/commit/8324e074c93c869bf0628d0ecc048965acd8d5aa))

## [1.0.1](https://github.com/alexhaller/ECL310_HA/compare/v1.0.0...v1.0.1) (2026-05-14)

### Bug Fixes

* add commit-analyzer and release-notes-generator to semantic-release ([b1e7cd9](https://github.com/alexhaller/ECL310_HA/commit/b1e7cd95cf008960ce12d0326d5cd85d027e760d))
* lower pymodbus constraint to >=3.10.0 ([dca2a53](https://github.com/alexhaller/ECL310_HA/commit/dca2a537dae4ba2ce552a987ec8e7c943d9145c0))
