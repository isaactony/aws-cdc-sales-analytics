locals {
  alarms = {
    failed-records = {
      why       = "The Lambda refused records. Look in errors/ and in the Lambda log"
      namespace = "ShopAnalytics", metric = "FailedRecords", statistic = "Sum"
      above     = 0, minutes = 1, dimensions = {}
    }
    failed-delivery = {
      why        = "Firehose could not write rows to the Iceberg tables"
      namespace  = "AWS/Firehose", metric = "DeliveryToIceberg.FailedRowCount", statistic = "Sum"
      above      = 0, minutes = 1
      dimensions = { DeliveryStreamName = aws_kinesis_firehose_delivery_stream.bronze.name }
    }
    transform-errors = {
      why        = "The Lambda crashed"
      namespace  = "AWS/Lambda", metric = "Errors", statistic = "Sum"
      above      = 0, minutes = 1
      dimensions = { FunctionName = aws_lambda_function.transform.function_name }
    }
    firehose-behind = {
      why        = "Firehose is more than five minutes behind the stream"
      namespace  = "AWS/Firehose", metric = "KinesisMillisBehindLatest", statistic = "Maximum"
      above      = 300000, minutes = 5
      dimensions = { DeliveryStreamName = aws_kinesis_firehose_delivery_stream.bronze.name }
    }
    dms-behind = {
      why       = "DMS is more than five minutes behind Postgres"
      namespace = "AWS/DMS", metric = "CDCLatencySource", statistic = "Maximum"
      above     = 300, minutes = 5
      dimensions = {
        ReplicationInstanceIdentifier = aws_dms_replication_instance.main.replication_instance_id
        ReplicationTaskIdentifier     = element(split(":", aws_dms_replication_task.shop.replication_task_arn), 6)
      }
    }
    log-on-disk = {
      why        = "Postgres has over 3 GB of change log on a 20 GB disk. Check for a slot nobody reads"
      namespace  = "AWS/RDS", metric = "TransactionLogsDiskUsage", statistic = "Maximum"
      above      = 3221225472, minutes = 5
      dimensions = { DBInstanceIdentifier = aws_db_instance.shop.identifier }
    }
    slot-growing = {
      why        = "Postgres is keeping over 2 GB of log for a slot nobody reads. It gives up at 4 GB"
      namespace  = "AWS/RDS", metric = "OldestReplicationSlotLag", statistic = "Maximum"
      above      = 2147483648, minutes = 5
      dimensions = { DBInstanceIdentifier = aws_db_instance.shop.identifier }
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "pipeline" {
  for_each = local.alarms

  alarm_name          = "${var.project}-${each.key}"
  alarm_description   = each.value.why
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  dimensions          = each.value.dimensions
  statistic           = each.value.statistic
  period              = each.value.minutes * 60
  evaluation_periods  = 1
  threshold           = each.value.above
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [local.alerts]
  ok_actions          = [local.alerts]
}

# An email now and every three hours until this layer is destroyed. A forgotten pipeline costs about $2 a day.
resource "aws_scheduler_schedule" "still_running" {
  name                = "${var.project}-still-running"
  schedule_expression = "rate(3 hours)"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = local.alerts
    role_arn = aws_iam_role.reminder.arn
    input    = "The shop pipeline is running and costs about $0.09 an hour. Destroy it when you finish."
  }

  depends_on = [aws_iam_role_policy.reminder]
}
