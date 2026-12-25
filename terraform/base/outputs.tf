output "project" {
  value = var.project
}

output "region" {
  value = var.region
}

output "lake_bucket" {
  value = aws_s3_bucket.lake.bucket
}

output "bronze_database" {
  value = aws_glue_catalog_database.layer["bronze"].name
}

output "athena_workgroup" {
  value = aws_athena_workgroup.analytics.name
}

output "alerts_topic_arn" {
  value     = aws_sns_topic.alerts.arn
  sensitive = true # holds the account ID
}
