SHELL := bash

.PHONY: check verify case virtual arm simulate
check:
	cd firmware && cargo test --workspace --release --locked

verify: case virtual
	python3 tools/pages.py
	cd dist/pages && sha256sum --check SHA256SUMS.txt

case:
	npm --prefix tools ci --ignore-scripts --no-audit --no-fund
	python3 case/build.py

arm:
	cd firmware && cargo build --release --locked --target thumbv7em-none-eabihf -p w1-nrf -p w1-nvm -p w1-recovery
	cd firmware && bash device/build.sh

.PHONY: release-images
release-images: arm
	python3 firmware/release.py

SIMULATIONS := ble/test_upload.py bsp/tests/scan.py nrf/emulate.py nrf/selftest.py \
	device/handoff.py device/interactive.py device/board.py device/run.py
.PHONY: $(SIMULATIONS)
$(SIMULATIONS):
	python3 firmware/$@

simulate: release-images
	$(MAKE) --no-print-directory --keep-going --output-sync --jobs $(SIMULATIONS)

virtual:
	python3 firmware/lab/build.py

# Rebuild the board from its sources and check it against the house's rules.
.PHONY: hardware route stock
hardware:
	python3 hardware/circuit.py
	python3 hardware/fab.py
	python3 hardware/analysis.py --summary > hardware/fab/analysis.txt
	set -o pipefail; python3 hardware/check.py | tee hardware/fab/checks.txt

# Route again. The same sources give the same routes.
route:
	python3 hardware/route.py

# Read live stock and prices.
stock:
	python3 hardware/stock.py
