// Python's repr() of a float64, which json.dumps uses for every float (S3-B23).
//
// repr() prints the shortest decimal string that parses back to the same double, choosing the one
// nearest the exact value among strings of that length (David Gay's mode 0), in fixed notation when
// the decimal exponent lies in [-4, 16) and in scientific notation otherwise ("1e-05", "1e+16").
// The shortest digits are found by asking the runtime for a correctly rounded E-format string at
// increasing precision and keeping the first that round-trips; a neighbour in the last digit is
// tried as well, which covers the doubles just above a power of two whose lower rounding interval
// is half as wide.

using System;
using System.Globalization;
using System.Text;

namespace SceneLab.V2.Json
{
    public static class PythonFloat
    {
        public static string Repr(double value)
        {
            if (double.IsNaN(value) || double.IsInfinity(value))
            {
                throw new JsonFormatException("non-finite floats have no JSON form");
            }
            if (value == 0.0)
            {
                return BitConverter.DoubleToInt64Bits(value) < 0 ? "-0.0" : "0.0";
            }
            bool negative = value < 0;
            double magnitude = Math.Abs(value);
            ShortestDigits(magnitude, out string digits, out int exponent);
            string body = Format(digits, exponent);
            return negative ? "-" + body : body;
        }

        /// <summary>
        /// The shortest significant digits d1d2..dn (no trailing zeros) and the exponent e such that
        /// d1.d2..dn x 10^e parses back to <paramref name="magnitude"/> exactly.
        /// </summary>
        public static void ShortestDigits(double magnitude, out string digits, out int exponent)
        {
            for (int precision = 1; precision <= 17; precision++)
            {
                string text = magnitude.ToString("E" + (precision - 1).ToString(CultureInfo.InvariantCulture), CultureInfo.InvariantCulture);
                Split(text, out string candidate, out int candidateExponent);
                if (RoundTrips(candidate, candidateExponent, magnitude))
                {
                    Normalise(candidate, candidateExponent, out digits, out exponent);
                    return;
                }
                if (precision < 17)
                {
                    foreach (int step in new[] { 1, -1 })
                    {
                        if (TryStep(candidate, candidateExponent, step, out string neighbour, out int neighbourExponent)
                            && RoundTrips(neighbour, neighbourExponent, magnitude))
                        {
                            Normalise(neighbour, neighbourExponent, out digits, out exponent);
                            return;
                        }
                    }
                }
            }
            // G17 always round-trips; reaching here means the runtime's E17 formatting was not exact.
            string fallback = magnitude.ToString("E16", CultureInfo.InvariantCulture);
            Split(fallback, out string fallbackDigits, out int fallbackExponent);
            Normalise(fallbackDigits, fallbackExponent, out digits, out exponent);
        }

        private static void Split(string eFormat, out string digits, out int exponent)
        {
            int e = eFormat.IndexOf('E');
            string mantissa = eFormat.Substring(0, e);
            exponent = int.Parse(eFormat.Substring(e + 1), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture);
            digits = mantissa.Replace(".", string.Empty);
        }

        private static bool RoundTrips(string digits, int exponent, double magnitude)
        {
            string text = digits.Substring(0, 1) + (digits.Length > 1 ? "." + digits.Substring(1) : string.Empty)
                + "E" + exponent.ToString(CultureInfo.InvariantCulture);
            double parsed;
            try
            {
                parsed = double.Parse(text, NumberStyles.Float, CultureInfo.InvariantCulture);
            }
            catch (OverflowException)
            {
                // A candidate rounded above double.MaxValue: Mono throws where CoreCLR returns infinity.
                return false;
            }
            return BitConverter.DoubleToInt64Bits(parsed) == BitConverter.DoubleToInt64Bits(magnitude);
        }

        // Adds step (+1 or -1) in the last digit of d1.d2..dn x 10^e, keeping n digits.
        private static bool TryStep(string digits, int exponent, int step, out string result, out int resultExponent)
        {
            var chars = digits.ToCharArray();
            int i = chars.Length - 1;
            if (step > 0)
            {
                while (i >= 0 && chars[i] == '9')
                {
                    chars[i] = '0';
                    i--;
                }
                if (i < 0)
                {
                    // 99..9 + 1 = 100..0: one more digit before the point, same length.
                    result = "1" + new string('0', chars.Length - 1);
                    resultExponent = exponent + 1;
                    return true;
                }
                chars[i]++;
            }
            else
            {
                while (i >= 0 && chars[i] == '0')
                {
                    chars[i] = '9';
                    i--;
                }
                if (i < 0)
                {
                    result = null;
                    resultExponent = 0;
                    return false;
                }
                chars[i]--;
                if (i == 0 && chars[0] == '0')
                {
                    // 10..0 - 1 = 99..9 one decade lower; keep the digit count.
                    result = new string('9', chars.Length);
                    resultExponent = exponent - 1;
                    return true;
                }
            }
            result = new string(chars);
            resultExponent = exponent;
            return true;
        }

        private static void Normalise(string digits, int exponent, out string trimmed, out int normalisedExponent)
        {
            trimmed = digits.TrimEnd('0');
            if (trimmed.Length == 0)
            {
                trimmed = "0";
            }
            normalisedExponent = exponent;
        }

        // CPython format_float_short with mode 'r' and Py_DTSF_ADD_DOT_0.
        private static string Format(string digits, int exponent)
        {
            int decimalPoint = exponent + 1;
            var builder = new StringBuilder();
            if (decimalPoint > -4 && decimalPoint <= 16)
            {
                if (decimalPoint <= 0)
                {
                    builder.Append("0.");
                    builder.Append('0', -decimalPoint);
                    builder.Append(digits);
                }
                else if (decimalPoint < digits.Length)
                {
                    builder.Append(digits, 0, decimalPoint);
                    builder.Append('.');
                    builder.Append(digits, decimalPoint, digits.Length - decimalPoint);
                }
                else
                {
                    builder.Append(digits);
                    builder.Append('0', decimalPoint - digits.Length);
                    builder.Append(".0");
                }
                return builder.ToString();
            }
            builder.Append(digits[0]);
            if (digits.Length > 1)
            {
                builder.Append('.');
                builder.Append(digits, 1, digits.Length - 1);
            }
            builder.Append('e');
            builder.Append(exponent < 0 ? '-' : '+');
            builder.Append(Math.Abs(exponent).ToString("00", CultureInfo.InvariantCulture));
            return builder.ToString();
        }
    }
}
