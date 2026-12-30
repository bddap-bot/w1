SHELL := bash

.PHONY: release viewers boards mechanical power check tests studio
release: studio tests
	python3 tools/package.py

viewers: mechanical power
	npm --prefix tools ci --no-audit --no-fund
	python3 tools/build.py

boards:
	bash W1C/src/rebuild.sh
	python3 W1C/src/audit.py > W1C/checks/audit.txt

mechanical: boards
	python3 W1C/src/case.py
	python3 W1C/src/qr.py

power:
	cd studies/Power && python3 study.py > summary.txt

check:
	cd firmware && cargo test --workspace --release --locked
	python3 W1C/src/cuts.py
	cd W1C/firmware && cargo test --locked --release --lib

tests: check
	python3 W1C/src/power.py
	cd W1C/firmware && bash build.sh && python3 emulate.py && python3 linktest.py

studio: viewers
	@command -v convert >/dev/null
	cd tools/dist && blender -b -t 6 --python-exit-code 1 -P ../studio.py
	convert tools/dist/W1C-Assembly-and-Print.png -strip -quality 93 tools/dist/assembly.jpg

.PHONY: publish
export TAG
publish:
	bash tools/publish.sh

.PHONY: d2 preview virtual arm simulate
d2:
	npm --prefix tools ci --ignore-scripts --no-audit --no-fund
	python3 studies/W1D/fit.py
	python3 studies/W1D/rail.py > dist/W1D/rail.txt
	python3 studies/W1D/viewer.py
	python3 studies/W1D/print.py
	python3 studies/W1D/electrical/check.py
	python3 studies/W1D/electrical/board.py

arm:
	cd firmware && cargo build --release --locked --target thumbv7em-none-eabihf -p w1-nrf -p w1-nvm -p w1-recovery
	cd firmware && bash device/build.sh

simulate: arm
	cd firmware && python3 device/run.py
	python3 firmware/bsp/tests/scan.py

virtual:
	cd firmware && cargo build --release --locked --target wasm32-unknown-unknown -p w1-lab
	python3 firmware/lab/build.py

preview: d2 virtual
	python3 tools/preview.py
	cd dist/preview && sha256sum --check SHA256SUMS.txt
