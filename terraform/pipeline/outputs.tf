output "database_host" {
  value     = aws_db_instance.shop.address
  sensitive = true
}

output "admin_secret_arn" {
  value     = aws_secretsmanager_secret.admin.arn
  sensitive = true
}

output "dms_secret_arn" {
  value     = aws_secretsmanager_secret.dms.arn
  sensitive = true
}

output "task_arn" {
  value     = aws_dms_replication_task.shop.replication_task_arn
  sensitive = true
}

output "stream_name" {
  value = aws_kinesis_stream.changes.name
}

output "firehose_name" {
  value = aws_kinesis_firehose_delivery_stream.bronze.name
}
