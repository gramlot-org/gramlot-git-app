class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "gh_artifact_version",
            pkey="id",
            name_long="Artifact Version",
            name_plural="Artifact Versions",
            caption_field="name",
        )
        tbl.options().sysFields()
        tbl.column("git_host_id", size="22", group="_", name_long="Git Host").relation(
            "git_host.id", relation_name="artifact_versions", foreign_key=True, onDelete="raise"
        )
        tbl.column("github_id", dtype="L", indexed=True, name_long="GitHub ID")
        tbl.compositeColumn("host_github_id", columns="git_host_id,github_id", unique=True)
        tbl.column("artifact_id", size="22", group="_", name_long="Artifact").relation(
            "gh_artifact.id", relation_name="versions", foreign_key=True, onDelete="cascade"
        )
        tbl.column("name", indexed=True, name_long="Version Name")
        tbl.column("description", name_long="Description")
        tbl.column("license", name_long="License")
        tbl.column("url", name_long="API URL")
        tbl.column("html_url", name_long="Web URL")
        tbl.column("artifact_html_url", name_long="Artifact Web URL")
        tbl.column("github_created_at", dtype="DHZ", indexed=True, name_long="GitHub Created")
        tbl.column("github_updated_at", dtype="DHZ", indexed=True, name_long="GitHub Updated")
        tbl.column("github_deleted_at", dtype="DHZ", name_long="GitHub Deleted")
        tbl.column("metadata", dtype="X", name_long="Metadata")
