PY ?= $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)

.PHONY: demo test app
demo:
	$(PY) album.py demo
test:
	$(PY) album.py test
app:
	bash viewer/mac/build_app.sh build
