""" Format output filenames using a user-configurable template. """


class FilenameFormatter(object):
    """ Builds an output filename from a user-supplied template.

    The template uses Python's format syntax. The following fields are available:

    * ``name`` - the statement name of the extractor, e.g. "Vanguard Quarterly Statement"
    * ``start_date`` / ``end_date`` - datetimes for the statement period; datetime
      format specs are supported, e.g. ``{end_date:%Y-%m-%d}``
    * ``year`` / ``month`` / ``day`` - the components of the end date
    * ``quarter`` - the calendar quarter of the end date (1-4)

    Statement files are PDFs, so ``.pdf`` is appended when the rendered name does
    not already end with it.
    """

    def __init__(self, template):
        self.template = template

    def format(self, name, start_date, end_date):
        """ Return the filename for a statement described by the given values. """
        fields = {
            'name': name,
            'start_date': start_date,
            'end_date': end_date,
            'year': end_date.year,
            'month': end_date.month,
            'day': end_date.day,
            'quarter': (end_date.month - 1) // 3 + 1,
        }
        filename = self.template.format(**fields)
        if not filename.lower().endswith('.pdf'):
            filename += '.pdf'
        return filename


def build_filename(extractor, extracted_data, file_format=None):
    """ Return the output filename for a statement extracted by the given extractor.

    Without a user-provided file_format the extractor's default rename() is used.
    """
    if not file_format:
        return extractor.rename(extracted_data)
    name = extractor.NAME or type(extractor).__name__
    return FilenameFormatter(file_format).format(
        name,
        extracted_data.get_start_date(),
        extracted_data.get_end_date())
