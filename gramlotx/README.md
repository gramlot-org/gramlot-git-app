# Git App for GramlotX

The desktop project uses the packaged Kajenn SPA Page and the same catalog,
view definitions and Asqueel model as the web preview. It does not import an
installed gramlot-git-app package or depend on a web preview process.

To build a new editable project on a Mac with GramlotX, run these commands
from the repository root with a free project name in the active profile.

```sh
python3 -B gramlotx/assemble.py "$HOME/Library/Application Support/GramlotX/projects"
gramlotx export gitapp
```

The assembler refuses to overwrite an existing project. It combines the
manifest, desktop page, guide and theme with the shared Python sources and
model. Review the project before opening the exported gitapp.grapp in the
same GramlotX profile. Local export trust is scoped to the exporting profile.

GramlotX assigns gx_gitapp to the installed application and gx_dev-gitapp
to its editable preview. On first open, the page creates the schema and
example data only in the assigned database. Existing gitapp schemas are
left alone. Subsequent browsing is read-only. The sample user table in adm
only supports foreign keys. The installed app can also read GitHub and Forgejo through REST. Per-server tokens use the Mac Keychain. No webhook is active.

The toolbar offers Home, Refresh, Connect and Chat. The right pane stays mounted while navigating. The preview supports local /aiuto only. The installed app uses the GramlotX model selector and sends chat text on explicit submission.
