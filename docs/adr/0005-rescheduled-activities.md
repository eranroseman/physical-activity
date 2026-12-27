# Keep rescheduled activities in their original weekly file

Moving a planned activity from Sunday to Monday could leave two active commitments if a write to either week fails. We keep one identifier and append each confirmed date change to the original weekly file, so a move requires one write. The destination file alone omits incoming moves, so weekly views and exports resolve the latest agreed date across files and link back to the original entry.
