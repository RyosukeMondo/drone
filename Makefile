IMAGE ?= drone-sim:px4-v1.17.0
RUN   ?= runs/latest

.PHONY: gate test lint sim-image faults report figures figures-3d starter qiita
gate: lint test                ## fast gate: lint + unit tests (no simulator)

lint:
	uv run ruff check src tests
	uv run ruff format --check src tests

test:
	uv run pytest -q

sim-image:                     ## build PX4 v1.17 SITL + Gazebo Harmonic image
	docker build -t $(IMAGE) sim

faults:                        ## run the full fault matrix against SITL (~6 min)
	rm -rf $(RUN) && uv run dronectl faults --out $(RUN)

report:                        ## page, video and posts for $(RUN) (+ $(ALSO) for repeatability)
	uv run dronectl report $(RUN) --content content $(if $(ALSO),--also $(ALSO))

figures:                       ## article PNGs from the final runs
	uv run dronectl figures runs/final-1 --also runs/final-2 runs/final-3 --out docs/content/ja/img

starter:                       ## starter articles + figures (from content/ja/starter/facts.toml) into docs/
	uv run dronectl starter-figures --out docs/content/ja/starter/img
	cp content/ja/starter/0*.md docs/content/ja/starter/
	uv run dronectl starter-sns

qiita:                         ## post/update the starter articles on Qiita (token from the vault)
	secret exec login/qiita/token -- sh -c 'QIITA_TOKEN="$$SECRET_VALUE" uv run dronectl starter-sns --post-qiita'

figures-3d:                    ## Gazebo re-render of the logged flights (CPU, ~30 s)
	uv run dronectl render3d runs/final-1 --out docs/content/ja/img
