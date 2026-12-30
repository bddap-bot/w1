SHELL := bash
STUDIES := studies/W1C-2L studies/W1C-Compact-4L studies/W1C-Compact-2L

.PHONY: release viewers boards mechanical power check tests studio
release: studio tests
	python3 tools/package.py

viewers: mechanical power
	npm --prefix tools ci --no-audit --no-fund
	python3 tools/build.py

boards:
	bash W1C/src/rebuild.sh
	python3 W1C/src/audit.py > W1C/checks/audit.txt
	set -e; for board in $(STUDIES); do \
		(cd "$$board" && bash src/rebuild.sh && python3 src/compare.py ../../W1C > checks/compare.txt); \
	done

mechanical: boards
	python3 W1C/src/case.py
	python3 W1C/src/qr.py

power:
	cd studies/Power && python3 study.py > summary.txt

check:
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
