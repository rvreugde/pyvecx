# Games

Put Vectrex games (`.vec`, `.bin` or `.gam`) in this folder and they show up in
the menu of PyVecx. Mine Storm is not here: it is part of the system ROM.

These games come with PyVecx. Both were written for the Vectrex by Malban, who
released them into the public domain:

| File | Game | Origin |
|---|---|---|
| `Karl_Quappe.bin` | Karl Quappe | [Malban](https://github.com/malbanGit/Vide/tree/master/codelib/CompleteReleases/Malban/KarlQuappe) |
| `release.bin` | Release | [Malban](https://github.com/malbanGit/Vide/tree/master/codelib/CompleteReleases/Malban/VRelease), based on the mobile game by Gimogames and made with their permission |

They are not covered by the license of PyVecx.

Git ignores every other file in this folder, so that games are not published by
accident. To add one that may be distributed, make an exception for it in
`.gitignore` and add it to the table above.
