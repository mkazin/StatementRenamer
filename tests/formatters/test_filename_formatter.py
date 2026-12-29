from datetime import datetime

from statement_renamer.extractors.extractor import DateExtractor, ExtractedData
from statement_renamer.extractors.vanguard import VanguardDateExtractor
from statement_renamer.formatters.filename_formatter import FilenameFormatter, build_filename


def _dates(start, end):
    return ExtractedData(datetime(*start), datetime(*end))


def test_format_year_month_and_name():
    formatter = FilenameFormatter('{year}-{month:02} {name}')
    name = formatter.format(
        'Vanguard Quarterly Statement',
        datetime(2017, 1, 1),
        datetime(2017, 12, 31))
    assert name == '2017-12 Vanguard Quarterly Statement.pdf'


def test_format_supports_datetime_format_specs():
    formatter = FilenameFormatter('{end_date:%Y-%m-%d} {name}')
    name = formatter.format(
        'Vanguard Quarterly Statement',
        datetime(2017, 1, 1),
        datetime(2017, 12, 31))
    assert name == '2017-12-31 Vanguard Quarterly Statement.pdf'


def test_format_start_and_end_dates():
    formatter = FilenameFormatter('{start_date:%m/%d/%Y} - {end_date:%m/%d/%Y} {name}')
    name = formatter.format(
        'Chase Slate Statement',
        datetime(2017, 11, 1),
        datetime(2017, 12, 1))
    assert name == '11/01/2017 - 12/01/2017 Chase Slate Statement.pdf'


def test_format_quarter():
    formatter = FilenameFormatter('{year}-Q{quarter} {name}')
    expected_quarters = [(1, 1), (2, 1), (3, 1), (4, 2), (6, 2), (9, 3), (10, 4), (12, 4)]
    for month, quarter in expected_quarters:
        name = formatter.format('Vanguard Quarterly Statement',
                                datetime(2017, 1, 1),
                                datetime(2017, month, 28))
        assert name == '2017-Q{} Vanguard Quarterly Statement.pdf'.format(quarter)


def test_format_does_not_duplicate_pdf_extension():
    formatter = FilenameFormatter('{year}-{month:02} {name}.pdf')
    name = formatter.format(
        'Vanguard Quarterly Statement',
        datetime(2017, 1, 1),
        datetime(2017, 12, 31))
    assert name == '2017-12 Vanguard Quarterly Statement.pdf'


def test_build_filename_defaults_to_extractor_rename():
    extractor = VanguardDateExtractor()
    data = _dates((2016, 12, 31), (2017, 12, 31))
    assert build_filename(extractor, data) == '2017-Q4 Vanguard Quarterly Statement.pdf'
    assert build_filename(extractor, data, '') == '2017-Q4 Vanguard Quarterly Statement.pdf'


def test_build_filename_uses_file_format_and_extractor_name():
    extractor = VanguardDateExtractor()
    data = _dates((2016, 12, 31), (2017, 12, 31))
    assert build_filename(extractor, data, '{end_date:%Y-%m-%d} {name}') == (
        '2017-12-31 Vanguard Quarterly Statement.pdf')
    assert build_filename(extractor, data, '{year}-{month:02} {name}') == (
        '2017-12 Vanguard Quarterly Statement.pdf')


def test_build_filename_falls_back_to_class_name():
    class UnnamedExtractor(DateExtractor):
        @staticmethod
        def match(text):
            return True

        def extract(self, text):
            return _dates((2017, 1, 1), (2017, 12, 31))

    data = _dates((2017, 1, 1), (2017, 12, 31))
    assert build_filename(UnnamedExtractor(), data, '{year} {name}') == (
        '2017 UnnamedExtractor.pdf')
