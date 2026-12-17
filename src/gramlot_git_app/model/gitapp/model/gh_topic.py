class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "gh_topic",
            pkey="name",
            name_long="GitHub Topic",
            name_plural="GitHub Topics",
            caption_field="name",
            lookup=True,
        )
        tbl.options().sysFields(id=False)
        tbl.column("name", name_long="Topic Name")
