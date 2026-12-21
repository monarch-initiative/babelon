SRC_DIR = src
SCHEMA_DIR = $(SRC_DIR)/babelon/schema
SOURCE_FILES := $(shell find $(SCHEMA_DIR) -name '*.yaml')
SCHEMA_NAMES = $(patsubst $(SCHEMA_DIR)/%.yaml, %, $(SOURCE_FILES))

SCHEMA_NAME = babelon
SCHEMA_SRC = $(SCHEMA_DIR)/$(SCHEMA_NAME).yaml
TGTS = graphql jsonschema shex owl csv graphql python

#GEN_OPTS = --no-mergeimports
GEN_OPTS = 

all: gen stage
gen: $(patsubst %,gen-%,$(TGTS))
clean:
	rm -rf target/
	rm -rf docs/
	mkdir target/

t:
	echo $(SCHEMA_NAMES)

echo:
	echo $(patsubst %,gen-%,$(TGTS))

test: all

install:
	. environment.sh
	pip install -r requirements.txt

tdir-%:
	mkdir -p target/$*

stage: $(patsubst %,stage-%,$(TGTS))
stage-%: gen-%
	cp -pr target/$* .


###  -- PYTHON --
# TODO: modularize imports
gen-python: $(patsubst %, target/python/%.py, $(SCHEMA_NAMES))
.PHONY: gen-python
target/python/%.py: $(SCHEMA_DIR)/%.yaml  tdir-python
	gen-py-classes --no-mergeimports $(GEN_OPTS) $< > $@

###  -- MARKDOWN DOCS --
# TODO: modularize imports. For now imports are merged.
gen-graphql: target/graphql/$(SCHEMA_NAME).graphql
target/graphql/%.graphql: $(SCHEMA_DIR)/%.yaml tdir-graphql
	gen-graphql $(GEN_OPTS) $< > $@

###  -- JSON schema --
# TODO: modularize imports. For now imports are merged.
gen-jsonschema: target/jsonschema/$(SCHEMA_NAME).schema.json
target/jsonschema/%.schema.json: $(SCHEMA_DIR)/%.yaml tdir-jsonschema
	gen-json-schema $(GEN_OPTS) -t transaction $< > $@

###  -- Shex --
# one file per module
gen-shex: $(patsubst %, target/shex/%.shex, $(SCHEMA_NAMES))
target/shex/%.shex: $(SCHEMA_DIR)/%.yaml tdir-shex
	gen-shex --no-mergeimports $(GEN_OPTS) $< > $@

###  -- CSV --
# one file per module
gen-csv: $(patsubst %, target/csv/%.csv, $(SCHEMA_NAMES))
target/csv/%.csv: $(SCHEMA_DIR)/%.yaml tdir-csv
	gen-csv $(GEN_OPTS) $< > $@

###  -- OWL --
# TODO: modularize imports. For now imports are merged.
gen-owl: target/owl/$(SCHEMA_NAME).owl.ttl
.PHONY: gen-owl
target/owl/%.owl.ttl: $(SCHEMA_DIR)/%.yaml tdir-owl
	gen-owl $(GEN_OPTS) $< > $@

###  -- RDF (direct mapping) --
# TODO: modularize imports. For now imports are merged.
gen-rdf: target/rdf/$(SCHEMA_NAME).ttl
target/rdf/%.ttl: $(SCHEMA_DIR)/%.yaml tdir-rdf
	gen-rdf $(GEN_OPTS) $< > $@

###  -- LinkML --
# linkml (copy)
# one file per module
gen-linkml: target/linkml/$(SCHEMA_NAME).yaml
target/linkml/%.yaml: $(SCHEMA_DIR)/%.yaml tdir-limkml
	cp $< > $@

###  -- DOCUMENTATION WEBSITE --
# The site is built by mkdocs from docs/, which is assembled here from the
# hand-written pages in src/docs/ and the LinkML-generated schema reference.
# docs/ is a build directory: edit src/docs/ instead.
DOCDIR = docs
MKDOCS = poetry run mkdocs

gendoc:
	rm -rf $(DOCDIR)
	mkdir -p $(DOCDIR)
	cp -rf $(SRC_DIR)/docs/* $(DOCDIR)
	poetry run gen-doc -d $(DOCDIR)/schema $(SCHEMA_SRC)
.PHONY: gendoc

docs-build: gendoc
	$(MKDOCS) build --strict
.PHONY: docs-build

# Test the documentation locally on http://127.0.0.1:8000/babelon/
docserve: gendoc
	$(MKDOCS) serve
.PHONY: docserve

deploy-doc: gendoc
	$(MKDOCS) gh-deploy --force --strict
.PHONY: deploy-doc

translations: $(HP_TRANSLATIONS)

cli_test:
	babelon example tests/tmp/example.babelon.tsv
	babelon parse tests/data/hpo_dutch.xliff -o tests/tmp/parsed.babelon.tsv
	babelon prepare-translation tests/tmp/example.babelon.tsv \
				--oak-adapter pronto:tests/data/hp-testsubset.obo \
				--language-code de \
				--field rdfs:label --field IAO:0000115 \
				-o tests/tmp/example-augmented.babelon.tsv

	#export OPENAI_API_KEY="sk-FILLINBEFORERUN" &&\
	#babelon translate tests/tmp/example-augmented.babelon.tsv -o tests/tmp/example-translated.babelon.tsv
	babelon statistics tests/tmp/example-translated.babelon.tsv
	babelon convert tests/tmp/example-translated.babelon.tsv --output-format json -o tests/tmp/example-translated.babelon.json
	babelon convert tests/tmp/example-translated.babelon.tsv --output-format owl -o tests/tmp/example-translated.babelon.owl
