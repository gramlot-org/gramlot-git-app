class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "gh_topic_link",
            pkey="id",
            name_long="GitHub Topic Link",
            name_plural="GitHub Topic Links",
            caption_field="topic_name",
        )
        tbl.options().sysFields()
        tbl.column("topic_name", name_long="Topic").relation(
            "gh_topic.name", relation_name="links", foreign_key=True, onDelete="cascade"
        )
        tbl.column("repository_id", size="22", group="_", name_long="Repository").relation(
            "repository.id", relation_name="topic_links", foreign_key=True, onDelete="cascade"
        )
        tbl.compositeColumn("topic_repository", columns="topic_name,repository_id", unique=True)
