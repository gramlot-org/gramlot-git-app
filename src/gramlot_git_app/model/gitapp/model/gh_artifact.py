class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "gh_artifact",
            pkey="id",
            name_long="GitHub Artifact",
            name_plural="GitHub Artifacts",
            caption_field="name",
        )
        tbl.options().sysFields()
        tbl.column("git_host_id", size="22", group="_", name_long="Git Host").relation(
            "git_host.id", relation_name="artifacts", foreign_key=True, onDelete="raise"
        )
        tbl.column("github_id", dtype="L", indexed=True, name_long="GitHub ID")
        tbl.compositeColumn("host_github_id", columns="git_host_id,github_id", unique=True)
        tbl.column("organization_id", size="22", group="_", name_long="Organization").relation(
            "organization.id", relation_name="artifacts", foreign_key=True, onDelete="cascade"
        )
        tbl.column("repository_id", size="22", group="_", name_long="Repository").relation(
            "repository.id", relation_name="artifacts", foreign_key=True, onDelete="setnull"
        )
        tbl.column("owner_id", size="22", group="_", name_long="Owner").relation(
            "gh_user.id", relation_name="owned_artifacts", foreign_key=True, onDelete="setnull"
        )
        tbl.column("name", indexed=True, name_long="Name")
        tbl.column(
            "package_type", size=":16", indexed=True, name_long="Package Type", name_short="Type"
        )
        tbl.column("visibility", size=":16", indexed=True, name_long="Visibility")
        tbl.column("version_count", dtype="L", name_long="Version Count", name_short="Versions")
        tbl.column("url", name_long="API URL")
        tbl.column("html_url", name_long="Web URL")
        tbl.column("github_created_at", dtype="DHZ", indexed=True, name_long="GitHub Created")
        tbl.column("github_updated_at", dtype="DHZ", indexed=True, name_long="GitHub Updated")
        tbl.column("metadata", dtype="X", name_long="Metadata")
        tbl.formulaColumn(
            "num_versions",
            select={
                "table": "gitapp.gh_artifact_version",
                "columns": "COUNT(*)",
                "where": "$artifact_id=#THIS.id",
            },
            dtype="L",
            name_long="Synced Versions",
        )
