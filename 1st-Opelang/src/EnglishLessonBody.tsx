import { localizedHref } from "./i18n";

type Row = readonly [string, string, string];
function Cases({ rows }: { rows: readonly Row[] }) {
  return (
    <div className="edge-case-table">
      <div className="edge-case-table-head">
        <span>Expression</span>
        <span>Result</span>
        <span>Explanation</span>
      </div>
      {rows.map(([expression, result, note]) => (
        <div key={expression}>
          <code>{expression}</code>
          <code>{result}</code>
          <span>{note}</span>
        </div>
      ))}
    </div>
  );
}

export function EnglishLessonBody({
  id,
  operatorRows,
}: {
  id: string;
  operatorRows: readonly (readonly string[])[];
}) {
  switch (id) {
    case "overview":
      return (
        <>
          <h2>Program structure</h2>
          <p>
            There are no statements or dedicated block constructs. Assignment
            and operator definitions are expressions that return values. Combine
            operations with <code>;</code>.
          </p>
          <ul>
            <li>Values include numbers, arrays, unit, and exceptions.</li>
            <li>Only numeric zero is false.</li>
            <li>
              Write comments as <code>(* comment *)</code>. Comments can be
              nested.
            </li>
          </ul>
        </>
      );
    case "basics":
      return (
        <>
          <h2>Assignment</h2>
          <p>
            <code>x &lt;- 20</code> assigns 20 to x and returns 20.{" "}
            <code>20 -&gt; x</code> assigns in the opposite direction and
            returns the same value.
          </p>
          <h2>Array elements</h2>
          <p>
            <code>items @ index</code> accesses an element. Elements can also be
            assignment targets, including nested indexing and compound
            assignment.
          </p>
        </>
      );
    case "operators":
      return (
        <>
          <p>
            Distinct standard precedence levels are at least 10 apart. At equal
            precedence, left-associative operators take priority over
            right-associative operators.
          </p>
          <div className="operator-reference-table">
            <div>
              <span>Precedence</span>
              <span>Operator</span>
              <span>Purpose</span>
            </div>
            {operatorRows.map(([p, op, description, path], index) => (
              <div key={index}>
                <span>{p}</span>
                <code>{op}</code>
                <a href={localizedHref(path!)}>{description}</a>
              </div>
            ))}
          </div>
        </>
      );
    case "operator-arithmetic":
      return (
        <>
          <h2>Accepted values</h2>
          <p>
            Binary <code>+ - * /</code> and unary <code>+ -</code> require
            numbers. Arrays, unit, and unavailable values produce <code>—</code>
            . Exceptions propagate.
          </p>
          <h2>Division by zero</h2>
          <p>
            Division by zero does not throw. The runtime uses JavaScript
            numbers, so the result can be Infinity or NaN.
          </p>
          <Cases
            rows={[
              ["1 / 0", "Infinity", "Positive number divided by zero"],
              ["-1 / 0", "-Infinity", "Negative number divided by zero"],
              ["0 / 0", "NaN", "Zero divided by zero"],
              ["(1, 2) + 3", "—", "An array is not a number"],
              ["(1 ^! 9) + 2", "exception(9)", "Exceptions propagate"],
            ]}
          />
        </>
      );
    case "operator-bitwise":
      return (
        <>
          <h2>Conversion to 32-bit integers</h2>
          <p>
            Bitwise operations truncate fractional parts and discard bits beyond
            32 bits. Infinity converts to zero.
          </p>
          <h2>Shift counts</h2>
          <p>
            Shifts and rotations use only the lowest five bits of the count: 32
            becomes 0 and 33 becomes 1. <code>&gt;&gt;</code> preserves the
            sign; <code>&gt;&gt;&gt;</code> fills with zeros and returns a
            nonnegative value. <code>rol</code> and <code>ror</code> rotate left
            and right.
          </p>
          <Cases
            rows={[
              ["5.9 | 0", "5", "Truncate the fraction"],
              ["1 << 33", "2", "33 & 31 is 1"],
              ["-1 >> 1", "-1", "Preserve the sign"],
              ["-1 >>> 1", "2147483647", "Zero-fill right shift"],
              ["(1 / 0) | 0", "0", "Infinity converts to zero"],
            ]}
          />
        </>
      );
    case "operator-arrays":
      return (
        <>
          <h2>Construction and repetition</h2>
          <p>
            <code>,</code> concatenates operands, expanding array operands by
            one level. <code>value # count</code> repeats a value or array. The
            language sets no maximum count. The JavaScript runtime cannot
            construct arrays longer than <code>2^32 - 1</code>; available memory
            also limits allocation.
          </p>
          <h2>Element access</h2>
          <p>
            <code>a @ b</code> requires an array on the left and an in-bounds
            nonnegative integer on the right. Invalid access returns{" "}
            <code>—</code>, not an exception.
          </p>
          <Cases
            rows={[
              ["0 # 0", "[]", "An empty array"],
              ["0 # 2.5", "—", "Counts must be integers"],
              [
                "0 # 4294967296",
                "—",
                "Exceeds the JavaScript runtime's array length limit",
              ],
              ["(10, 20) @ 0.5", "—", "Indices must be integers"],
              ["(10, 20) @ 2", "—", "Out of bounds"],
            ]}
          />
        </>
      );
    case "operator-io":
      return (
        <>
          <h2>Streams</h2>
          <p>
            Stream 0 is standard input, 1 is standard output, and 2 is standard
            error. Stream numbers must be nonnegative integers. In the browser
            and CLI, reading other streams returns an empty array. Writes to
            streams other than 1 and 2 are not displayed as standard output.
          </p>
          <h2>read</h2>
          <p>
            <code>stream ? count</code> reads at most count elements. A zero
            count or EOF returns an empty array. Counts must be nonnegative
            integers. The language sets no maximum count, but runtime array and
            memory limits apply.
          </p>
          <h2>write and byte conversion</h2>
          <p>
            <code>stream ! value</code> accepts numbers or arrays of numbers and
            returns the number of top-level elements written. The browser and
            CLI truncate fractions and write the lowest eight bits as a byte.
            Unit and unavailable values cannot be written; exceptions
            short-circuit write.
          </p>
          <Cases
            rows={[
              ["1 ! 65.9", "1", "Writes byte 65 (A)"],
              ["1 ! -1", "1", "Writes byte 255"],
              ["1 ! 256", "1", "Writes byte 0"],
              ["0 ? 0", "[]", "Consumes no input"],
              ["0 ? 1.5", "—", "Counts must be integers"],
              ["1 ! (0 ^! 1)", "—", "Unit cannot be written"],
            ]}
          />
        </>
      );
    case "operator-logic":
      return (
        <>
          <h2>Truth values</h2>
          <p>
            Only numeric zero is false. Other numbers and arrays, including
            empty arrays, are true. Unit and unavailable values cannot be tested
            and produce <code>—</code>.
          </p>
          <h2>Skipping the right operand</h2>
          <p>
            <code>a &amp;&amp; b</code> returns a when a is false.{" "}
            <code>a || b</code> returns a when a is true. In these cases, b is
            not evaluated, including its assignments and I/O. Exceptions
            propagate.
          </p>
          <Cases
            rows={[
              ["0 && (1 ! 65)", "0", "No output"],
              ["1 || (1 ! 65)", "1", "No output"],
              ["(0 # 0) || 7", "[]", "Empty arrays are true"],
              ["missing && 7", "—", "An unavailable value cannot be tested"],
            ]}
          />
        </>
      );
    case "operator-assignment":
      return (
        <>
          <h2>Assignment targets</h2>
          <p>
            Use an identifier or a chain of <code>@</code> accesses rooted in an
            identifier. Ordinary assignment can create a variable. If a target
            is invalid, assignment still returns the evaluated value without
            updating anything.
          </p>
          <h2>Compound assignment</h2>
          <p>
            <code>a op&lt;- b</code> and <code>a -&gt;op b</code> apply op to
            the old value before updating the target. A valid target is updated
            when a result can be computed. Exceptions propagate without
            assignment.
          </p>
          <Cases
            rows={[
              ["a <- b <- 3", "3", "Both variables become 3"],
              ["3 -> a -> b", "3", "Both variables become 3"],
              ["1 <- 9", "9", "No assignment to the literal"],
              ["1 +<- 2", "3", "Returns the computed result"],
              [
                "items <- 0 # 2 ; items @ 9 <- 7",
                "7",
                "Invalid index: no update",
              ],
              [
                "missing +<- 2",
                "—",
                "Compound assignment needs an existing value",
              ],
            ]}
          />
        </>
      );
    case "operator-exceptions":
      return (
        <>
          <h2>Throwing and catching</h2>
          <p>
            <code>condition ^! value</code> throws value if the numeric
            condition is nonzero. Zero returns unit without evaluating the
            payload. <code>protected !? fallback</code> evaluates fallback only
            for an exception. <code>target !?&lt;- protected</code> unwraps and
            assigns an exception payload; <code>protected -&gt;!? target</code>{" "}
            assigns in the other direction.
          </p>
          <h2>Short-circuit behavior</h2>
          <p>
            Exceptions short-circuit ordinary arithmetic, assignment,
            sequencing, and I/O. catch handles exceptions, but not unavailable
            values.
          </p>
          <Cases
            rows={[
              ["0 ^! (1 ! 65)", "()", "The payload is skipped"],
              ["(0 # 0) ^! 9", "—", "The condition must be numeric"],
              ["7 !? (1 ! 65)", "7", "Normal values skip the fallback"],
              ["1 ^! 404 !? 7", "7", "Catch returns the fallback"],
              ["error !?<- (1 ^! 404)", "404", "Bind the payload"],
            ]}
          />
        </>
      );
    case "operator-sequence":
      return (
        <>
          <h2>Left-associative by default</h2>
          <p>
            <code>a ; b</code> evaluates a, then b, and returns b. An
            unavailable value does not stop evaluation; an exception skips the
            remaining operand and propagates.
          </p>
          <h2>Right associativity</h2>
          <p>
            Making <code>;</code> right-associative evaluates b before a and
            returns a. Changing evaluation order this way also supports control
            flow through AST rebuilding.
          </p>
          <Cases
            rows={[
              ["1 ; 2", "2", "Returns the right operand by default"],
              ["missing ; 2", "2", "Unavailable values do not short-circuit"],
              ["(1 ^! 9) ; 2", "exception(9)", "Exceptions short-circuit"],
            ]}
          />
        </>
      );
    case "dynamic-operators":
      return (
        <>
          <Cases
            rows={[
              ["a {x} priority", "Change precedence", "Keep associativity"],
              [
                "a {x}> priority",
                "Change precedence",
                "Make x left-associative",
              ],
              [
                "a <{x} priority",
                "Change precedence",
                "Make x right-associative",
              ],
            ]}
          />
          <h2>The condition a</h2>
          <p>
            When a is numeric zero, update the rule and rebuild the AST if it
            changes. Otherwise leave the rule unchanged. The expression returns
            the evaluated priority value in both cases. An exception propagates
            and prevents the change.
          </p>
          <h2>Resuming after a rebuild</h2>
          <ol>
            <li>Remember the control node being evaluated.</li>
            <li>Reparse the whole source with the updated operator table.</li>
            <li>
              Resume at the same control node, retaining its previously
              evaluated operands.
            </li>
          </ol>
          <p>
            The control node's newly grouped children are not evaluated again.
            Continue with its parent or the parent's other operand.
          </p>
        </>
      );
    case "evaluation-failure":
      return (
        <>
          <h2>When an operand has no value</h2>
          <p>
            After rebuilding the AST, a subtree that should precede the resumed
            node may not have been evaluated. Its parent receives the
            unavailable value <code>—</code>. The resumed control node itself
            still returns its retained priority value.
          </p>
          <h2>The example</h2>
          <ol>
            <li>Give ; and x precedence 100.</li>
            <li>Lower x to 0, then raise it to 110.</li>
            <li>The last control node resumes and returns 110.</li>
            <li>
              The following + needs an unevaluated left subtree, so the final
              result is —.
            </li>
          </ol>
          <p>
            Unavailable values are not exceptions and cannot be caught. A
            left-associative ; can return its right value even when the left
            value is unavailable. Already evaluated values are retained; newly
            grouped descendants of the resumed control node are skipped.
          </p>
        </>
      );
    case "operator-definitions":
      return (
        <>
          <pre className="lesson-syntax">
            <code>
              {"[body]{left operator right [external ...]}>(precedence)"}
            </code>
          </pre>
          <p>
            The trailing &gt; specifies left associativity. Put &lt; before the
            central declaration for right associativity:{" "}
            <code>{"[body]<{left operator right}(precedence)"}</code>.
            Precedence must evaluate to an integer. A successful definition
            returns unit.
          </p>
          <h2>Variable scope</h2>
          <p>
            Parameters and variables created in the body are local to each call.
            List shared external variables in square brackets inside the
            declaration. Nested operator definitions and local rule changes are
            scoped to the call.
          </p>
        </>
      );
    case "sample-echo":
      return (
        <>
          <p>
            Define x and y with the same precedence as sequencing. At EOF, lower
            x's precedence to jump past output. Make y right-associative to jump
            back to input.
          </p>
          <ol>
            <li>Read one byte from stream 0.</li>
            <li>If the byte is nonzero, write it to stream 1.</li>
            <li>Change y's associativity and return to reading.</li>
          </ol>
          <p>
            This example uses zero as an EOF sentinel, so an input NUL byte also
            ends the loop.
          </p>
        </>
      );
    case "sample-quine":
      return (
        <>
          <p>
            The data array holds the remainder of the program as bytes. The
            program prints its prefix, the decimal representation of the array,
            and then the array as text.
          </p>
          <p>
            The digit-output loop uses operator precedence and associativity
            changes. No input or access to the source file is needed. Run the
            unmodified example to reproduce its source exactly, including the
            trailing newline. Editing the body requires updating the encoded
            array too.
          </p>
        </>
      );
    default:
      return null;
  }
}
