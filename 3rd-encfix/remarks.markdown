# encoding fix language

Often dealing with the world wide web we come across files encoded with the wrong encoding, sometimes several times over. This simple language is a utility to convert between encodings of different types :)

The interpreter has been tested on 3.10 and requires a relatively up-to-date version due to the use of type hinting.

## Examples

Occasionally, you'll see python programs like the following:

```python
exec(bytes("牰湩⡴䠢汥潬‬潗汲Ⅴ⤢",'u16')[2:])
```

It's caused by programmers mistakenly encoding their code in utf-16, requiring the unfortunate `exec` workaround. This error is seen especially often for longer programs, hurting readability and portability. Luckily our language can deal with this error simply:

```
+utf_16_le
```

Running `python3 interpreter.py`, with the input `牰湩⡴䠢汥潬‬潗汲Ⅴ⤢` then gives the expected input (namely the original program, `print("Hello, World!")`). (due to limitations in the language, the output appears quoted)

The following example is a more advanced use of the language, and allows us to see how the language works:

```
# pad.enc
+punycode/-u8/+utf_8_sig/-kz1048/+ptcp154/-utf_8/+cp864/-mac_arabic/+idna/-idna
+mac_arabic/-cp1251/+iso8859_5/-cp1257/+iso8859_10/-cp855/+koi8_r/-iso8859_6/+cp1256/-koi8_r/+cp855/-mac_arabic
```

Each line defines a set of transformations to attempt on the current string. A `+` character is interpreted as `str.encode()`, while `-` codes `bytes.decode`. So the first line is interpreted as `c = c.encode('punycode').decode('u8') ...` in python.

The interpreter works much like FRACTRAN. It repeatedly searches for the first line from the top that can be applied to the current value stored. If no such line is found, the interpreter terminates.

Running the program (with `python3 interpreter.py pad.enc`) the behavior becomes clear:

```
abc         -> ((((((((((((((((((((((((((((((abc))))))))))))))))))))))))))))))
hello world -> ((((((((((((((((((((((((((hello world))))))))))))))))))))))))))
```

Exercises:

1. What does the first line do?
2. What does the second line do?
3. How does the program terminate? (hint: is `+idna/-idna` a no-op?)

Other examples:

- `capitalize.enc` takes lowercase letters + space and capitalizes them.
- `swapbin.enc` expects a binary numbers and inverts the bits
- `transpose.enc` swaps all adjacent pairs of characters

Some programs don't require any output. Try `hw.enc`! In case you ever misplace a file or delete some data, that actually just means you just misencoded it - and there's likely a program to restore it. Isn't that beautiful?
