# Plans against a pretend AWS. Needs no account and costs nothing.
mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["us-east-1a", "us-east-1b"] }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
}

override_data {
  target = data.terraform_remote_state.base
  values = {
    outputs = {
      lake_bucket      = "shop-lake-test"
      bronze_database  = "shop_bronze"
      alerts_topic_arn = "arn:aws:sns:us-east-1:123456789012:shop-alerts"
    }
  }
}

variables {
  my_ip = "192.0.2.10" # an address reserved for examples
}

run "smallest_sizes" {
  command = plan

  assert {
    condition     = aws_db_instance.shop.instance_class == "db.t4g.micro" && !aws_db_instance.shop.multi_az
    error_message = "The database must stay the smallest, in one zone."
  }
  assert {
    condition = (
      aws_dms_replication_instance.main.replication_instance_class == "dms.t3.small"
      && !aws_dms_replication_instance.main.multi_az
    )
    error_message = "DMS must stay the smallest, in one zone."
  }
  assert {
    condition     = aws_kinesis_stream.changes.shard_count == 1
    error_message = "One shard is enough."
  }
}

run "only_one_laptop_gets_in" {
  command = plan

  assert {
    condition     = aws_vpc_security_group_ingress_rule.laptop.cidr_ipv4 == "192.0.2.10/32"
    error_message = "Postgres must accept one address only."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.dms.cidr_ipv4 == null
    error_message = "DMS must be let in by its security group, not by an address."
  }
}

run "log_cannot_fill_the_disk" {
  command = plan

  assert {
    condition = alltrue([
      for name, value in { "rds.logical_replication" = "1", "max_slot_wal_keep_size" = "4096", "rds.force_ssl" = "1" } :
      contains([for p in aws_db_parameter_group.cdc.parameter : "${p.name}=${p.value}"], "${name}=${value}")
    ])
    error_message = "Logical replication, the log limit and TLS must all be set."
  }
}

run "dms_carries_whole_rows_and_waits" {
  command = plan

  assert {
    condition     = !aws_dms_replication_task.shop.start_replication_task
    error_message = "The task must not start before Firehose is ready."
  }
  assert {
    condition     = jsondecode(aws_dms_replication_task.shop.replication_task_settings).BeforeImageSettings.ColumnFilter == "all"
    error_message = "Deletes must carry the whole row."
  }
  assert {
    condition     = length(jsondecode(aws_dms_replication_task.shop.table_mappings).rules) == 8
    error_message = "All eight tables must be copied, and nothing else."
  }
  assert {
    condition     = aws_dms_endpoint.target.kinesis_settings[0].include_transaction_details
    error_message = "Silver sorts by commit time and log position."
  }
}

run "nothing_survives_destroy" {
  command = plan

  assert {
    condition = (
      aws_db_instance.shop.skip_final_snapshot
      && aws_secretsmanager_secret.admin.recovery_window_in_days == 0
      && aws_db_instance.shop.backup_retention_period == 0
      && aws_secretsmanager_secret.dms.recovery_window_in_days == 0
    )
    error_message = "No snapshot, backup or secret may be left behind."
  }
}

run "whole_internet_is_refused" {
  command = plan

  variables {
    my_ip = "0.0.0.0"
  }

  expect_failures = [var.my_ip]
}
