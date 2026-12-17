class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "webhook_event",
            pkey="id",
            name_long="Webhook Event",
            name_plural="Webhook Events",
            caption_field="delivery_id",
        )
        tbl.options().sysFields()
        tbl.column("delivery_id", notnull=True, indexed=True, name_long="Delivery ID")
        tbl.column("event", indexed=True, name_long="Event")
        tbl.column("action", indexed=True, name_long="Action")
        tbl.column(
            "git_host_id", notnull=True, size="22", group="_", name_long="Git Host"
        ).relation(
            "git_host.id", relation_name="webhook_events", foreign_key=True, onDelete="raise"
        )
        tbl.column("repo_id", size="22", name_long="Repository").relation(
            "repository.id", relation_name="webhook_events", foreign_key=True, onDelete="setnull"
        )
        tbl.column("organization_id", size="22", name_long="Organization").relation(
            "organization.id", relation_name="webhook_events", foreign_key=True, onDelete="setnull"
        )
        tbl.aliasColumn("repo_group", "@repo_id.repo_group", name_long="Group")
        tbl.column("received_at", dtype="DHZ", indexed=True, name_long="Received At")
        tbl.column("payload", dtype="X", name_long="Payload")
        tbl.column("issue_id", size="22", group="_", name_long="Issue").relation(
            "issue.id", relation_name="webhook_events", foreign_key=True, onDelete="setnull"
        )
        tbl.column("pull_request_id", size="22", group="_", name_long="Pull request").relation(
            "pull_request.id", relation_name="webhook_events", foreign_key=True, onDelete="setnull"
        )
        tbl.compositeColumn("host_delivery", columns="git_host_id,delivery_id", unique=True)
        tbl.column("processing", size=":12", indexed=True, name_long="Processing state")
        tbl.column("attempts", dtype="I", name_long="Attempts")
        tbl.column("normalized", dtype="T", name_long="Normalized event JSON")
        tbl.column("sage_sent", dtype="B", name_long="Acknowledged by Sage")
        tbl.column("ci_sent", dtype="B", name_long="Acknowledged by CI")
