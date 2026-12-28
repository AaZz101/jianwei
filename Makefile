PYTHON ?= python3
JIANWEI = $(PYTHON) -B -m jianwei

.PHONY: help setup preferences desktop mobile updates resume build check today new preview review critic accept test browser rehearse verify
help:
	@$(JIANWEI) --help
	@echo "make verify    核对站点、运行单元测试、全刊浏览器测试和临时出刊演练"

setup preferences desktop mobile updates resume build check today:
	$(JIANWEI) $@

new preview review critic accept:
	$(JIANWEI) $@ $(DATE)

test:
	$(PYTHON) -B -m unittest discover -s tests -v

browser: check
	npm test

rehearse:
	$(PYTHON) -B tests/rehearsal.py

verify: test browser rehearse

.PHONY: dist
dist:
	$(PYTHON) -B tools/dist.py
