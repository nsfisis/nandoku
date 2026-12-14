# Selectional

A selection-driven esolang.

## Overview

Selectional is a programming language that performs self-editing by repeatedly updating a selected range of source code and executing commands within that range.

## Language specifications

### Syntax rules

A Selectional source code is a single Unicode string.

It can contain any Unicode characters, and there are no syntax errors.

### States

A Selectional **program** is initialized by being given a single string and has the following states:

- **code**: a single Unicode string; defaults to the given string.

- **start position**: a signed integer; defaults to `0`.

- **end position**: a signed integer; defaults to the character count up to the first `\n` in the code; otherwise, the total character count in the code.

- **variables**: 26 signed integer variables from `a` to `z`; defaults to `0` for each.

- **command queue**: a queue of characters representing commands; defaults to empty.

- **pending result**: a nullable signed integer; defaults to null.

### Clipboard

A program may execute a **subprogram**.

All programs share a **clipboard**.
The clipboard holds a single Unicode string.

To **flush** a pending result means to consume the pending result, convert it into a string, and copy it to the clipboard.

### Selection

The least non-negative remainder obtained by dividing a signed integer by (total character count + 1) is called the **normalized position**.

A normalized position represents the index between characters in a string (with `0` at the beginning and the total character count at the end).

The pair of the normalized start and end positions is called the **selector**.

The substring represented by a selector is called the **selection**.
If the normalized start position is greater than the normalized end position, the substring will be in the reverse order of the original string.

To **reselect** a substring of code means to set the program's start and end positions to the normalized values ​​representing that substring while preserving the state of whether they are inverted.

If the length of the selection is `0`, it is considered not inverted.

### Interpreter behavior

The interpreter behaves as follows based on a single source code and a single input string:

1. Copy the input string to the clipboard.

2. Initialize a program with the source code and execute it.

3. Output the return value of the program to standard output.

### Program execution flow

The interpreter executes an initialized program by repeating the following:

Evaluate the following conditions from the top and perform the single operation corresponding to the first match.

- If the command queue is not empty:
  - Dequeue a character from it and execute the corresponding command.

- If the pending result is not null:
  - Flush it.

- If the length of the selection is not `0`:
  - Enqueue each of those characters into the command queue in order.

- Otherwise:
  - Return the current code and terminate the program.

### Command execution flow

The interpreter executes a command as follows:

1. If the command cannot be executed, terminate its execution immediately.

2. If the command requires an argument, it consumes and uses the pending result. If the pending result is null, uses -1 instead.

3. If the command requires no argument, flush the pending result if it is not null.

4. Execute the command.

5. If the command returns a value, assign it to the pending result.

### Command list

All Unicode characters are commands.

| Char    | Meaning                | Arg | Return | Execution details                                                                                                                            |
| ------- | ---------------------- | --- | ------ | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `'`     | Get code point         | -   | Yes    | Dequeue from the command queue and return the Unicode code point of the character, or `-1` if the queue is empty.                            |
| `"`     | Copy string literal    | -   | -      | Dequeue from the command queue until it becomes empty or `"` is dequeued, and concatenate each character other than `"` to copy as a string. |
| `` ` `` | Copy the rest          | -   | -      | Dequeue from the command queue until it becomes empty, and concatenate each character to copy as a string.                                   |
| `#`     | Comment the rest       | -   | -      | Dequeue from the command queue until it becomes empty.                                                                                       |
| `$`     | Parse int              | -   | Yes    | Parse the part of selection matching `/^\s*[+-]?[0-9]+/` (ASCII) into a signed decimal integer and return it; return 0 if there is no match. |
| `!`     | Copy subprogram result | -   | -      | Execute the selection as code in a subprogram and copy the return value.                                                                     |
| `?`     | Copy Unicode char set  | -   | -      | Copy a string from the Unicode character set (a string of length `0x110000`) using the selector.                                             |
| `.`     | Cut selection          | -   | -      | Cut selection and reselect it.                                                                                                               |
| `:`     | Copy selection         | -   | -      | Copy selection.                                                                                                                              |
| `,`     | Delete selection       | -   | -      | Delete selection and reselect it.                                                                                                            |
| `;`     | Paste to selection     | -   | -      | Paste clipboard to selection and reselect it.                                                                                                |
| `[`     | Set start position     | Yes | -      | Set the start position to the arg.                                                                                                           |
| `]`     | Set end position       | Yes | -      | Set the end position to the arg.                                                                                                             |

Sorry, I'm out of time; please check the implementation for the rest.

## How to run

```bash
$ python3 main.py examples/hello.selectional
```

with input

```bash
$ python3 main.py examples/cat.selectional -i examples/cat.selectional
```

```bash
$ python3 main.py examples/cat.selectional -e "meow🐱"
```

debug

```bash
$ python3 main.py examples/hello.selectional -d
```

## Examples

* hello.selectional: Prints `"Hello, World!\n"`.
  * First round
    * `4]`: Select up to `#`.
    * `,`: Delete the selection.
    * `#`: Ignore the remaining commands.
  * Second round
    * The program will terminate because no command is selected.

* cat.selectional: Echos input.
  * `;`: Paste from the clipboard
  * `[`: Align the starting position to the end of the code (`-1`).

* az.selectional: Prints all alphabets in lower case.
  * At first glance, it might seem that the code could end with `[` instead of `0]`. However, if the original code length is `10`, the starting position `a` becomes `97 % 10 = 7` and the ending position `{` becomes `123 % 10 = 3`, causing the copied string to be pasted in reverse.

* quine.selectional: Prints self.
  * Zero-byte code terminates immediately.

* operations.selectional: Demonstrate the binary operations.

* fizzbuzz.selectional: Plays FizzBuzz game until input number (positive integer).
