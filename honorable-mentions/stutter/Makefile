# Toplevel Makefile for Stutter language.
#
# Run "make" to build the interpretor.
# Run "make test" to build the interpretor and run tests.
#
# See source/Makefile for additional dependencies.

ifeq ($(OSTYPE),cygwin)
TARGET = stutter.exe
else
TARGET = stutter
endif

all: $(TARGET)

$(TARGET): source/release_build/stutter.exe
	cp $< $@

source/release_build/stutter.exe: $(wildcard source/*.cc) $(wildcard source/*.h)
	$(MAKE) -C source release

test: test_hello_world test_fizzbuzz test_cat test_primes test_fluent test_quine test_mandelbrot test_encode1 test_encode2 test_sort test_mod_jpeg test_nyaruko test_remarks

test_hello_world: hello_world.txt.txt $(TARGET)
	bash -c "./$(TARGET) $< | diff <(echo 'Hello world!') -"

test_fizzbuzz: fizzbuzz.txt.txt $(TARGET)
	bash -c "./$(TARGET) $< | md5sum -c <(echo 'd0e6e868d231a6e1fbd87cc2c092676b  -') --quiet"

test_cat: cat.txt.txt $(TARGET)
	./$(TARGET) $< < $< | diff $< -

test_primes: primes.txt.txt $(TARGET)
	bash -c "./$(TARGET) $< | md5sum -c <(echo '2d2382f376350089fd94503d7da478db  -') --quiet"

test_fluent: quine.txt quine.txt.txt $(TARGET)
	./$(TARGET) -fluent $< | diff quine.txt.txt -

test_quine: quine.txt.txt $(TARGET)
	./$(TARGET) $< | diff $< -

test_mandelbrot: mandelbrot.txt.txt $(TARGET)
	bash -c "./$(TARGET) $< | md5sum -c <(echo '9e71602d6a52ab5f84e7d1ab4d4a7263  -') --quiet"

test_encode1: encode.txt.txt $(TARGET)
	./$(TARGET) $< < $< | ./$(TARGET) | diff $< -

test_encode2: encode.txt.txt $(TARGET)
	./$(TARGET) $< < $< | ./$(TARGET) $< | ./$(TARGET) | ./$(TARGET) | diff $< -

test_sort: sort.txt.txt $(TARGET)
	bash -c "./$(TARGET) $< < $< | md5sum -c <(sort $< | md5sum) --quiet"

test_mod_jpeg: mod_jpeg.txt.txt source/nyaruko.jpg nyaruko.txt.txt.jpg $(TARGET)
	./$(TARGET) $< < source/nyaruko.jpg | diff -q nyaruko.txt.txt.jpg -

test_nyaruko: nyaruko.txt.txt.jpg $(TARGET)
	bash -c "./$(TARGET) $< | md5sum -c <(echo '50f57a4809e49349a164eeae486c33cd  -') --quiet"

test_remarks: remarks.markdown $(TARGET)
	bash -c "./$(TARGET) $< | md5sum -c <(echo '74b35211346befe35744f673bbf2bdef  -') --quiet"

clean:
	$(MAKE) -C source clean
	rm -f $(TARGET)
