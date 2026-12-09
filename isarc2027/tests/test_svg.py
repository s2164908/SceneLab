import xml.etree.ElementTree as ET

import pytest

from analysis.svg import Svg, SvgError, num, text_width

NS = "{http://www.w3.org/2000/svg}"


@pytest.mark.parametrize(
    ("value", "text"),
    [(0, "0"), (12, "12"), (0.5, "0.5"), (1.0, "1"), (-0.0, "0"), (-0.001, "0"), (2.349, "2.35"), (2.341, "2.34"),
     (100.10, "100.1"), (-3.456, "-3.46")],
)
def test_num_is_fixed_point_without_trailing_zeros_or_minus_zero(value, text):
    assert num(value) == text


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), True])
def test_num_refuses_what_is_not_a_finite_number(value):
    with pytest.raises(SvgError):
        num(value)


def _figure() -> Svg:
    svg = Svg(120.5, 80, "A title", "A description")
    svg.rect(1, 2, 30, 4.567, fill="#1b9e77", stroke=None, stroke_width=0.5, fill_opacity=0.5)
    svg.line(0, 0, 10.004, 10, stroke="#000", stroke_dasharray="6 3")
    svg.circle(5, 5, 2.4, fill="#000")
    svg.polyline([(0, 0), (1.234, 5), (9, 9.999)], fill="none", stroke="#222")
    svg.open_group(opacity=0.5)
    svg.text(3, 9, "a < b & c", size=9.5, anchor="end", weight="bold", rotate=-90)
    svg.close_group()
    return svg


def test_the_output_is_well_formed_xml_with_the_expected_elements():
    root = ET.fromstring(_figure().to_string())
    assert root.tag == NS + "svg" and root.get("viewBox") == "0 0 120.5 80" and root.get("role") == "img"
    assert [c.tag.removeprefix(NS) for c in root] == ["title", "desc", "rect", "rect", "line", "circle", "polyline", "g"]
    assert root.find(NS + "title").text == "A title" and root.find(NS + "desc").text == "A description"
    rect = root.findall(NS + "rect")[1]  # the first is the white background
    assert rect.attrib == {"x": "1", "y": "2", "width": "30", "height": "4.57", "fill": "#1b9e77",
                           "stroke-width": "0.5", "fill-opacity": "0.5"}  # stroke=None is left out, _ becomes -
    assert root.find(NS + "line").get("stroke-dasharray") == "6 3" and root.find(NS + "line").get("x2") == "10"
    assert root.find(NS + "polyline").get("points") == "0,0 1.23,5 9,10"
    text = root.find(NS + "g").find(NS + "text")
    assert text.text == "a < b & c"  # escaped in the file, read back unescaped
    assert text.get("text-anchor") == "end" and text.get("transform") == "rotate(-90 3 9)"


def test_the_same_calls_give_the_same_bytes_and_the_text_is_ascii_without_a_timestamp():
    first, second = _figure().to_string(), _figure().to_string()
    assert first == second and first.isascii() and first.endswith("</svg>\n")
    assert "<?xml" not in first and "date" not in first.lower()


def test_non_ascii_text_is_refused():
    svg = Svg(10, 10, "t", "d")
    with pytest.raises(SvgError, match="non-ASCII"):
        svg.text(0, 0, "café")
    with pytest.raises(SvgError, match="non-ASCII"):
        Svg(10, 10, "t→", "d")


def test_text_width_grows_with_length_and_size():
    assert text_width("abcd", 10) == pytest.approx(2 * text_width("ab", 10))
    assert text_width("ab", 20) == pytest.approx(2 * text_width("ab", 10))


def test_unicode_text_is_written_as_character_references_and_the_file_stays_ascii():
    svg = Svg(10, 10, "t", "d")
    svg.text(1, 2, "a < 插值", unicode=True)
    out = svg.to_string()
    assert out.isascii() and "&#x63D2;&#x503C;" in out and "a &lt; " in out
    root = ET.fromstring(out)
    assert "".join(root.find(NS + "text").itertext()) == "a < 插值"
