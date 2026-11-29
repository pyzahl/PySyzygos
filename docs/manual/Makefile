# PySyzygos user manual: make -> pysyzygos_manual.pdf (LuaLaTeX, IBM Plex fonts from TeX Live)
MAIN = pysyzygos_manual

all: $(MAIN).pdf

# the release the manual describes (title page), from the one place for it
version.tex: ../../src/pysyzygos/version.py
	sed -nE 's/^__(version|codename)__ = "([^"]*)".*/\\newcommand{\\py\1}{\2}/p' $< > $@

$(MAIN).pdf: $(MAIN).tex $(wildcard ch_*.tex) version.tex
	latexmk -lualatex -interaction=nonstopmode -halt-on-error $(MAIN).tex

clean:
	latexmk -c $(MAIN).tex

.PHONY: all clean
