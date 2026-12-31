SHELL := bash

.PHONY: check verify
check:
	cd firmware && cargo test --workspace --release --locked

verify: override D2_CHECK_FLAGS := --kicad
verify: preview
	# Regenerate the routed board and compare the checked inputs with the archive.
	W1D_ROUTE_DIAGNOSTICS=1 python3 studies/W1D/electrical/board.py --kicad
	python3 tools/pages.py
	python3 tools/test_board.py

.PHONY: d2 preview virtual arm simulate
d2:
	npm --prefix tools ci --ignore-scripts --no-audit --no-fund
	python3 studies/W1D/fit.py
	python3 studies/W1D/rail.py > dist/W1D/rail.txt
	python3 studies/W1D/viewer.py
	python3 studies/W1D/print.py
	python3 studies/W1D/electrical/check.py $(D2_CHECK_FLAGS)
	python3 studies/W1D/electrical/board.py $(D2_CHECK_FLAGS)
	python3 studies/W1D/electrical/bom.py
	python3 studies/W1D/electrical/fixture.py

arm:
	cd firmware && cargo build --release --locked --target thumbv7em-none-eabihf -p w1-nrf -p w1-nvm -p w1-recovery
	cd firmware && bash device/build.sh

simulate: arm
	python3 firmware/ble/test_upload.py
	python3 firmware/nrf/emulate.py
	python3 firmware/nrf/shutdown.py
	cd firmware && { rc=0; for test in device/{handoff,interactive,run}.py; do \
		python3 "$$test" || rc=1; done; exit $$rc; }
	python3 firmware/bsp/tests/scan.py

virtual:
	python3 firmware/lab/build.py

preview: d2 virtual
	python3 tools/preview.py
	cd dist/preview && sha256sum --check SHA256SUMS.txt
