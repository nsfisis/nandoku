CFLAGS  ?= -O2 -Wall
RUBY    ?= ruby
MASM    := $(RUBY) --yjit tools/asm.rb

ELVM_REPO   ?= https://github.com/shinh/ELVM
ELVM_COMMIT ?= 020d1d8cfead001e9866947d7072021ad22886da
ELVM_DIR    ?= elvm/ELVM

SAMPLES = samples/hello.magi samples/fizzbuzz.magi samples/bf.magi samples/magi.magi

all: magi $(SAMPLES)

magi: magi.c
	$(CC) $(CFLAGS) -o $@ $<

samples/hello.magi: samples/hello.masm tools/asm.rb tools/_scheduler.rb tools/_magi.rb
	$(MASM) --chunk 8 $< > $@

samples/fizzbuzz.magi: samples/fizzbuzz.masm tools/asm.rb tools/_scheduler.rb tools/_magi.rb
	$(MASM) $< > $@

samples/%.magi: elvm/%.c $(ELVM_DIR)/.magi-patch-applied tools/asm.rb tools/_scheduler.rb tools/_magi.rb
	$(ELVM_DIR)/out/8cc -S -I$(ELVM_DIR) -I$(ELVM_DIR)/libc -o $@.eir $<
	$(ELVM_DIR)/out/elc -magi $@.eir > $@.masm
	$(MASM) $@.masm > $@

elvm: $(ELVM_DIR)/.magi-patch-applied

$(ELVM_DIR)/.magi-patch-applied: elvm/magi-backend.patch
	test -d $(ELVM_DIR) || git clone $(ELVM_REPO) $(ELVM_DIR)
	git -C $(ELVM_DIR) reset -q --hard $(ELVM_COMMIT)
	git -C $(ELVM_DIR) clean -fdq
	git -C $(ELVM_DIR) submodule update --init 8cc
	git -C $(ELVM_DIR) apply $(CURDIR)/elvm/magi-backend.patch
	mkdir -p $(ELVM_DIR)/out && touch $(ELVM_DIR)/out/git_submodule.stamp
	$(MAKE) -C $(ELVM_DIR) out/8cc out/elc
	touch $@

test: all
	./magi samples/hello.magi                     | diff -q samples/hello.out -
	./magi samples/fizzbuzz.magi                  | diff -q samples/fizzbuzz.out -
	./magi samples/bf.magi < samples/hello.bf     | diff -q samples/bf.out -
	./magi samples/magi.magi < samples/hello.magi | diff -q samples/hello.out -
	@echo ok

.PHONY: all elvm test
