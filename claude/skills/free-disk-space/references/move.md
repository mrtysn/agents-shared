# Moving data to an external drive

1. Find the drive with `diskutil list external` and `mount`. It may be mounted outside
   `/Volumes` (NTFS through Mounty). Check its free space against what will be copied.
2. Look for a copy already there before copying.
3. One transfer at a time: `rsync -a <source>/ <target>/`.
4. Compare the copy byte for byte: `rsync -rnc --itemize-changes <source>/ <target>/`
   prints nothing for matching files.
5. Delete the source only when the user says to for that item, after telling them it matched.
6. Record both paths.
