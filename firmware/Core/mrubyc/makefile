MRBC = /home/zuflucht/mruby/mruby-compiler/bin/mrbc -vB

RUBY = $(wildcard *.rb)
RBC = $(RUBY:.rb=.c)

.PHONY : all
all: $(RBC)

%.c: %.rb
	$(MRBC) -B$(@:.c=) $^