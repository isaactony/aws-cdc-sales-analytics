# DMS insists on these two exact role names. They are shared by the whole account.
resource "aws_iam_role" "dms_vpc" {
  name               = "dms-vpc-role"
  assume_role_policy = local.trust["dms"]
}

resource "aws_iam_role_policy_attachment" "dms_vpc" {
  role       = aws_iam_role.dms_vpc.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonDMSVPCManagementRole"
}

resource "aws_iam_role" "dms_logs" {
  name               = "dms-cloudwatch-logs-role"
  assume_role_policy = local.trust["dms"]
}

resource "aws_iam_role_policy_attachment" "dms_logs" {
  role       = aws_iam_role.dms_logs.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonDMSCloudWatchLogsRole"
}

resource "aws_dms_replication_subnet_group" "main" {
  replication_subnet_group_id          = var.project
  replication_subnet_group_description = "Subnets for DMS"
  subnet_ids                           = aws_subnet.public[*].id

  depends_on = [aws_iam_role_policy_attachment.dms_vpc]
}

resource "aws_dms_replication_instance" "main" {
  replication_instance_id     = "${var.project}-dms"
  replication_instance_class  = "dms.t3.small" # the smallest on offer
  engine_version              = "3.6.1"
  allocated_storage           = 20
  multi_az                    = false
  publicly_accessible         = true # its way out to Kinesis without a NAT gateway
  replication_subnet_group_id = aws_dms_replication_subnet_group.main.id
  vpc_security_group_ids      = [aws_security_group.dms.id]
  auto_minor_version_upgrade  = false
  apply_immediately           = true

  depends_on = [aws_iam_role_policy_attachment.dms_logs, aws_route_table_association.public]
}

resource "aws_dms_endpoint" "source" {
  endpoint_id   = "${var.project}-postgres"
  endpoint_type = "source"
  engine_name   = "postgres"
  database_name = aws_db_instance.shop.db_name
  ssl_mode      = "require"

  secrets_manager_arn             = aws_secretsmanager_secret.dms.arn
  secrets_manager_access_role_arn = aws_iam_role.dms_secret.arn

  postgres_settings {
    plugin_name = "test-decoding" # the one plugin that supports REPLICA IDENTITY FULL

    # Capturing DDL needs a superuser. This user can only read, and new columns are tested in phase 6.
    capture_ddls = false

    # On a quiet database the slot would never move forward and the log would pile up. This writes a tiny row
    # every five minutes, in a schema of its own.
    heartbeat_enable    = true
    heartbeat_frequency = 5
    heartbeat_schema    = "dms"
  }

  depends_on = [aws_iam_role_policy.dms_secret, aws_secretsmanager_secret_version.dms]
}

resource "aws_dms_endpoint" "target" {
  endpoint_id   = "${var.project}-kinesis"
  endpoint_type = "target"
  engine_name   = "kinesis"

  kinesis_settings {
    stream_arn                  = aws_kinesis_stream.changes.arn
    service_access_role_arn     = aws_iam_role.dms_stream.arn
    message_format              = "json-unformatted" # one line per record
    include_transaction_details = true               # commit time and log position, which silver sorts by
    include_null_and_empty      = true
    include_partition_value     = false

    include_control_details        = false
    include_table_alter_operations = false
  }

  depends_on = [aws_iam_role_policy.dms_stream]
}

resource "aws_dms_replication_task" "shop" {
  replication_task_id      = "${var.project}-changes"
  migration_type           = "full-load-and-cdc"
  replication_instance_arn = aws_dms_replication_instance.main.replication_instance_arn
  source_endpoint_arn      = aws_dms_endpoint.source.endpoint_arn
  target_endpoint_arn      = aws_dms_endpoint.target.endpoint_arn

  # Started by hand. Firehose reads from the newest record, so it must be ready before the first one arrives.
  start_replication_task = false

  table_mappings = jsonencode({
    rules = [for number, table in local.tables : {
      "rule-type"      = "selection"
      "rule-id"        = tostring(number + 1)
      "rule-name"      = table
      "object-locator" = { "schema-name" = "shop", "table-name" = table }
      "rule-action"    = "include"
      "filters"        = []
    }]
  })

  replication_task_settings = jsonencode({
    BeforeImageSettings = {
      EnableBeforeImage = true
      FieldName         = "before-image"
      ColumnFilter      = "all" # a delete then carries the whole row, not only its key
    }
    # The full load sends records on 8 threads. Changes stay on one, in commit order.
    TargetMetadata = {
      ParallelLoadThreads         = 8
      ParallelLoadBufferSize      = 500
      ParallelLoadQueuesPerThread = 8
    }
    FullLoadSettings = {
      TargetTablePrepMode = "DO_NOTHING"
      MaxFullLoadSubTasks = 2 # one shard takes 1,000 records a second, so more would only be refused
    }
    Logging = {
      EnableLogging = true
    }
  })
}
