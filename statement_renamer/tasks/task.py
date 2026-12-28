import os

from tqdm import tqdm
from statement_renamer.extractors.extractor import ExtractorException
from statement_renamer.extractors.factory import ExtractorFactory
from statement_renamer.formatters.date_formatter import DateFormatter
from statement_renamer.readers.md5_reader import Md5Reader
from statement_renamer.readers.pdf_reader import PdfReader
from statement_renamer.readers.reader_exception import ReaderException
from .action import ActionType, Action


def walkdir(folder):
    """Walk through each files in a directory"""
    for dirpath, _, files in os.walk(folder):
        for filename in files:
            yield os.path.abspath(os.path.join(dirpath, filename))

class Task(object):

    class Config(object):

        @staticmethod
        def __get_val_or__(obj, field, default):
            if obj:
                return obj.get(field)
            return default

        @staticmethod
        def from_parser(parser):
            args = parser.parse_args()
            return Task.Config(
                location=args.location, quiet=args.quiet, verbose=args.verbose,
                simulate=args.simulate, hash_only=args.hash_only, extract_only=args.extract_only)

        def __init__(self, location,
                     quiet=False, verbose=False, simulate=False,
                     hash_only=False, extract_only=False):
            self.location = location
            self.quiet = quiet
            self.verbose = verbose
            self.simulate = simulate
            self.hash_only = hash_only
            self.extract_only = extract_only

    def __init__(self, parser, logger=None):
        self.config = Task.Config.from_parser(parser)
        # TODO: inject these
        self.reader = PdfReader()
        self.date_formatter = DateFormatter()
        self.logger = logger

        self.actions = []
        # Map each hash to the expected filename and the action keeping a copy.
        self._keepers = {}
        self.action_totals = {}


    def __reset_action_totals__(self):
        """ Sets up a map to track number of actions performed per action type """
        for action_type in ActionType:
            self.action_totals[action_type.name] = 0

    def __perform_actions__(self):
        for action in self.actions:
            if self.config.verbose:
                print('Action: {}'.format(action))
            self.logger.debug(action)
            self.act_on_file(action)

    def execute(self):
        self.actions.clear()
        self._keepers.clear()
        self.__reset_action_totals__()

        if os.path.isfile(self.config.location):
            self.determine_action_for_file(self.config.location)

        elif os.path.isdir(self.config.location):

            for curr_file in tqdm(walkdir(self.config.location),
                                  disable=self.config.quiet or self.config.verbose,
                                  desc='Processing Files', unit=' files'):
                dir_name = os.path.dirname(curr_file)
                curr_path = curr_file  # (dir_name + '/' + curr_file).replace('//', '/')
                self.logger.info('Processing: {}'.format(curr_path))
                if self.config.verbose:
                    print('Processing: {}'.format(curr_path))

                try:
                    self.determine_action_for_file(curr_path)
                except ReaderException as ex:
                    # print('Failed to read {} : {}'.format(
                    #     curr_path, str(ex)))
                    self.actions.append(Action.create_ignore_action(
                        curr_path, reason='Failed to read file {}'.format(curr_path)))
                    self.logger.exception(ex)
                    continue
                except ExtractorException as ex:
                    # print('Failed to extract {} : {}'.format(
                    #     curr_path, str(ex)))
                    self.actions.append(Action.create_ignore_action(
                        curr_path, reason=str(ex)))  # 'Failed to extract text from PDF'
                    self.logger.exception(ex)
                    continue
        else:
            print("Error: file or folder not found: {}".format(self.config.location))

        print('Done processing files')

        self.__perform_actions__()

        summary = 'Summary: ' + ', '.join(
            ['{}: {}'.format(key.capitalize(), self.action_totals[key])
             for key in self.action_totals.keys()])
        self.logger.debug(summary)
        if not self.config.quiet:
            if self.config.simulate:
                summary = 'SIMULATED ' + summary
            print(summary)

    def determine_action_for_file(self, filepath):
        """ Determine the action required on the specified file:
            - Checks for a duplicate using MD5 hash
            - Extracts text from the document
            - Extracts meaningful data from the document
            - Constructs the necessary Action to take on the file and appends
              it to the actions list
        """

        # A link is not an independent copy of the statement it points to.
        if not (self.config.hash_only or self.config.extract_only) and os.path.islink(filepath):
            self.actions.append(Action.create_ignore_action(
                filepath, reason='Symbolic link'))
            return

        file_hash = Md5Reader().parse(filepath)
        if self.config.hash_only:
            print('{} - {}'.format(file_hash, filepath))
            return

        if file_hash in self._keepers:
            self.actions.append(self._duplicate_action(filepath, file_hash))
            return

        # TODO: can PdfReader accept/process the same streamed data as Md5Reader?
        contents = self.reader.parse(filepath)

        if self.config.extract_only:
            print(contents)
            return

        extractor = ExtractorFactory.get_matching_extractor(contents)

        data = extractor.extract(contents)

        data.set_source(filepath)
        data.set_hash(file_hash)

        new_name = extractor.rename(data)
        old_name = os.path.basename(filepath)
        new_path = os.path.join(os.path.dirname(filepath), new_name)

        if old_name == new_name:
            action = Action.create_ignore_action(
                filepath, reason='Already named correctly')
        elif os.path.islink(new_path):
            action = Action.create_ignore_action(
                filepath, reason='Target is a symbolic link')
        elif os.path.isfile(new_path):
            existing_hash = Md5Reader().parse(new_path)
            if existing_hash == data.get_hash() and not os.path.samefile(filepath, new_path):
                reason = ('{} matches existing hash ({}) - shared by [{}].'.
                          format(data.get_source(), existing_hash, new_path))
                action = Action.create_delete_action(data.get_source(), reason=reason)

            else:
                action = Action.create_ignore_action(
                    filepath,
                    reason=(
                        'Target File [{}] already exists. Ignoring to avoid an overwrite.'
                        .format(new_name)))
        else:
            action = Action.create_rename_action(filepath, new_path)

        # A deleted source cannot stand in for its target later in the walk.
        if action.action_type is not ActionType.delete:
            self._keepers[file_hash] = (new_name, len(self.actions))
        self.actions.append(action)

    def _duplicate_action(self, filepath, file_hash):
        """Prefer an existing correct name over a pending rename in another directory."""
        new_name, index = self._keepers[file_hash]
        kept = self.actions[index]
        if os.path.samefile(filepath, kept.source):
            return Action.create_ignore_action(filepath, reason='Same file')

        reason = 'Duplicate hash: {}'.format(file_hash)
        if (os.path.basename(filepath) == new_name and
                os.path.basename(kept.source) != new_name):
            # Preserve an earlier ignore (e.g. a conflicting target).
            if kept.action_type is ActionType.rename:
                self.actions[index] = Action.create_delete_action(kept.source, reason=reason)
            self._keepers[file_hash] = (new_name, len(self.actions))
            return Action.create_ignore_action(filepath, reason='Already named correctly')

        return Action.create_delete_action(filepath, reason=reason)

    def _perform_rename_(self, action):
        """ Perform the rename operation in the provided Action """
        if os.path.isfile(action.target):
            error_text = (
                'Aborting action {} to avoid overwrite of target'.format(action))
            if not self.config.quiet:
                print(error_text)
            self.logger.error(error_text)
            return
        os.rename(action.source, action.target)

    def act_on_file(self, action):

        # Increment action total
        self.action_totals[action.action_type.name] += 1

        if self.config.simulate:
            if not self.config.quiet:
                print('SIMULATION ' + str(action))
            return

        if action.action_type is ActionType.rename:
            self._perform_rename_(action)

        elif action.action_type is ActionType.delete:
            os.remove(action.source)
