# AWS picks the end of the name, so the account ID never shows in a screenshot.
resource "aws_s3_bucket" "lake" {
  bucket_prefix = "${var.project}-lake-"
  force_destroy = true # synthetic data only, and nothing may be left behind
}

resource "aws_s3_bucket_public_access_block" "lake" {
  bucket                  = aws_s3_bucket.lake.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "lake" {
  bucket = aws_s3_bucket.lake.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_policy" "lake" {
  bucket = aws_s3_bucket.lake.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "OnlyEncryptedConnections"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.lake.arn, "${aws_s3_bucket.lake.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })

  depends_on = [aws_s3_bucket_public_access_block.lake]
}

# Nothing here expires table files. Iceberg tracks each file itself, and losing one breaks the table.
resource "aws_s3_bucket_lifecycle_configuration" "lake" {
  bucket = aws_s3_bucket.lake.id

  rule {
    id     = "athena-results"
    status = "Enabled"
    filter {
      prefix = "athena-results/"
    }
    expiration {
      days = 3
    }
  }

  rule {
    id     = "failed-records"
    status = "Enabled"
    filter {
      prefix = "errors/"
    }
    expiration {
      days = 30
    }
  }

  rule {
    id     = "unfinished-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

# dbt adds the layer to the name, so shop_silver holds the silver tables
resource "aws_glue_catalog_database" "layer" {
  for_each = toset(["bronze", "staging", "silver", "gold"])

  name         = "${var.project}_${each.key}"
  location_uri = "s3://${aws_s3_bucket.lake.bucket}/warehouse/${var.project}_${each.key}/"
}

resource "aws_athena_workgroup" "analytics" {
  name          = "${var.project}-analytics"
  force_destroy = true

  configuration {
    bytes_scanned_cutoff_per_query     = var.athena_scan_limit_bytes
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true

    engine_version {
      selected_engine_version = "Athena engine version 3"
    }

    result_configuration {
      output_location = "s3://${aws_s3_bucket.lake.bucket}/athena-results/"

      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}
