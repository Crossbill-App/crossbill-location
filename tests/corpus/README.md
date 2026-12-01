# Corpus

Public-domain books whose offsets are pinned in `pins.json`. `test_corpus.py` fails when
any pinned offset or book length changes, so an accidental change to the offset rule or
the parser fails CI. Regenerate the pins with `make pin-corpus` only for a deliberate
change, which is a major version bump.

| File | Book | Source |
|---|---|---|
| `alices-adventures-in-wonderland.epub` | Lewis Carroll, *Alice's Adventures in Wonderland*, illustrated by John Tenniel | https://standardebooks.org/ebooks/lewis-carroll/alices-adventures-in-wonderland/john-tenniel |
| `flatland.epub` | Edwin A. Abbott, *Flatland* | https://standardebooks.org/ebooks/edwin-a-abbott/flatland |
| `north-of-boston.epub` | Robert Frost, *North of Boston* | https://standardebooks.org/ebooks/robert-frost/north-of-boston |

The texts are in the public domain, and Standard Ebooks dedicates its own work on them to
the public domain under CC0 1.0. Every image file is replaced with a 1x1 placeholder of
the same format to keep the files small; images count zero and the library never reads
them. All other files are unchanged.
