# media-file-move Specification

## Purpose

Moves one file at a time to the same place in another existing month, or from outside the month folders into one, without ever changing its name.

## Requirements

### Requirement: A move keeps the file name

`move_media_file` SHALL take the source file's path and a destination folder, both relative to the media root, and SHALL move the file into that folder under its unchanged name. It SHALL NOT offer any way to give the file another name. On success it SHALL return the file's new path relative to the media root.

#### Scenario: Move to another month folder
- **WHEN** a client moves `2006/12/20070101-005257.DSCN1853.mov` to the existing folder `2007/01`
- **THEN** the file is at `2007/01/20070101-005257.DSCN1853.mov` and no longer in `2006/12`
- **AND** the tool returns `2007/01/20070101-005257.DSCN1853.mov`

#### Scenario: Not yet normalized file
- **WHEN** a client moves `2006/12/Obraz 036.jpg` to the existing folder `2006/10`
- **THEN** the file is at `2006/10/Obraz 036.jpg`

#### Scenario: Former destination path argument
- **WHEN** a client calls the tool with `destination_path` and without `destination_folder`
- **THEN** the call fails and no file is moved

### Requirement: A move changes only the month folder

For a file in a root-level `yyyy/MM` folder or below it, the destination SHALL be a root-level `yyyy/MM` folder followed by the same subfolders, compared exactly, including case. For any other file, the destination SHALL be a root-level `yyyy/MM` folder itself. Every other destination inside the media root SHALL be refused with an error that names the allowed form.

#### Scenario: Event folder keeps its name
- **WHEN** a client moves `2001/02/Sylwester/a.jpg` to the existing folder `2001/01/Sylwester`
- **THEN** the file is at `2001/01/Sylwester/a.jpg`

#### Scenario: Event file to another level or event
- **WHEN** a client moves `2001/02/Sylwester/a.jpg` to `2001/01`, `2001/01/Ferie` or `2001/01/Sylwester/dzien1`
- **THEN** each move is refused with an error naming `yyyy/MM/Sylwester`

#### Scenario: Month file into an event folder
- **WHEN** a client moves `2001/02/a.jpg` to `2001/02/Sylwester`
- **THEN** the move is refused

#### Scenario: Nested folders
- **WHEN** a client moves `2001/02/Sylwester/dzien1/a.jpg` to the existing folder `2001/01/Sylwester/dzien1`
- **THEN** the move succeeds

#### Scenario: File from outside the month folders
- **WHEN** a client moves `import/a.jpg` or `2001/a.jpg` to the existing folder `2001/02`
- **THEN** the move succeeds

#### Scenario: File from outside to anywhere else
- **WHEN** a client moves `import/a.jpg` to `archiwum` or to `2001/02/Sylwester`
- **THEN** the move is refused

#### Scenario: Out of the dated folders
- **WHEN** a client moves `2001/02/a.jpg` to `import`, to `2001` or to the media root
- **THEN** the move is refused

### Requirement: The destination folder must exist and differ from the source folder

A move SHALL be refused when the destination is empty, does not exist, is not a folder, or is the folder that already holds the file. A move SHALL NOT create folders.

#### Scenario: Missing folder with an existing parent
- **WHEN** `2007` exists, `2007/01` does not, and a client moves `2006/12/a.mov` to `2007/01`
- **THEN** the move is refused with an error saying that the destination folder must exist
- **AND** `2006/12/a.mov` is unchanged and nothing named `01` is created in `2007`

#### Scenario: Destination is a file
- **WHEN** a client gives the path of an existing file as the destination folder
- **THEN** the move is refused and both files are unchanged

#### Scenario: Same folder
- **WHEN** a client moves `2001/02/a.jpg` to `2001/02`
- **THEN** the move is refused

#### Scenario: Empty destination
- **WHEN** a client moves a file to an empty destination folder string
- **THEN** the move is refused and the file is not moved to the media root

### Requirement: A move never overwrites

A move SHALL be refused when the destination folder already holds an entry with the file's name. It SHALL NOT overwrite that entry and SHALL NOT choose another name.

#### Scenario: Name already taken
- **WHEN** `2006/12/a.mov` and `2007/01/a.mov` both exist and a client moves `2006/12/a.mov` to `2007/01`
- **THEN** the move is refused with an error saying that the destination folder already has a file or folder with that name
- **AND** both files keep their content

#### Scenario: Entry appears during the move
- **WHEN** an entry with the file's name appears in the destination folder after the move was checked but before the file is placed there
- **THEN** the move fails and that entry is not overwritten

### Requirement: The source name must match the name on disk

A move SHALL be refused when the source folder has no entry spelled exactly as the file name the client gave, even if the filesystem finds the file regardless of case.

#### Scenario: Different case on a case-insensitive filesystem
- **WHEN** the disk holds `2001/02/photo.jpg`, the filesystem ignores case, and a client moves `2001/02/Photo.JPG` to `2001/03`
- **THEN** the move is refused and the file keeps its place and its name

### Requirement: A move stays inside the media root

A move SHALL accept only a regular file as its source. It SHALL refuse a source or destination folder that is absolute, contains `..`, leads outside the media root, or passes through a symbolic link or reparse point.

#### Scenario: Destination outside the media root
- **WHEN** a client moves a file to `/etc` or to `../other`
- **THEN** the move is refused and the file is unchanged

#### Scenario: Destination folder is a link
- **WHEN** the destination folder is a symbolic link, even to a folder inside the media root
- **THEN** the move is refused and the file is unchanged

#### Scenario: Source is a folder or a link
- **WHEN** a client gives a folder or a symbolic link as the source
- **THEN** the move is refused
