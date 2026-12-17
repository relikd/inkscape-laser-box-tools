VERSION := $(shell sed -nE 's|^version = "([^"]*)"|\1|p' pyproject.toml)


release:
	git archive HEAD --format zip --output "laser-box-tools-v$(VERSION).zip"
