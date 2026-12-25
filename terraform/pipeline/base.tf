# What the base layer made. That layer has to exist first.
data "terraform_remote_state" "base" {
  backend = "local"

  config = {
    path = "${path.module}/../base/terraform.tfstate"
  }
}

data "aws_caller_identity" "current" {}

locals {
  account  = data.aws_caller_identity.current.account_id
  bucket   = data.terraform_remote_state.base.outputs.lake_bucket
  database = data.terraform_remote_state.base.outputs.bronze_database
  alerts   = data.terraform_remote_state.base.outputs.alerts_topic_arn

  bucket_arn = "arn:aws:s3:::${local.bucket}"
  glue_arn   = "arn:aws:glue:${var.region}:${local.account}"

  tables = [
    "customers", "products", "inventory", "orders", "order_items", "payments", "deliveries", "refunds",
  ]
}
