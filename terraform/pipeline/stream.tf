resource "aws_kinesis_stream" "changes" {
  name             = "${var.project}-changes"
  shard_count      = 1 # 1,000 records or 1 MB a second. On-demand costs almost three times as much an hour
  retention_period = 24
  encryption_type  = "KMS"
  kms_key_id       = "alias/aws/kinesis"

  stream_mode_details {
    stream_mode = "PROVISIONED"
  }
}

resource "aws_cloudwatch_log_group" "transform" {
  name              = "/aws/lambda/${var.project}-transform"
  retention_in_days = 7
}

# Built by "make lambda". The same code always gives the same file.
resource "aws_lambda_function" "transform" {
  function_name    = "${var.project}-transform"
  description      = "Checks each DMS record and picks its bronze table"
  role             = aws_iam_role.transform.arn
  filename         = "${path.module}/../../build/transform.zip"
  source_code_hash = filebase64sha256("${path.module}/../../build/transform.zip")
  handler          = "transform.handler.handler"
  runtime          = "python3.12"
  architectures    = ["arm64"]
  memory_size      = 512
  timeout          = 60

  environment {
    variables = { BRONZE_DATABASE = local.database }
  }

  depends_on = [aws_cloudwatch_log_group.transform, aws_iam_role_policy.transform]
}

resource "aws_cloudwatch_log_group" "firehose" {
  name              = "/aws/kinesisfirehose/${var.project}-bronze"
  retention_in_days = 7
}

resource "aws_cloudwatch_log_stream" "firehose" {
  name           = "delivery"
  log_group_name = aws_cloudwatch_log_group.firehose.name
}

resource "aws_kinesis_firehose_delivery_stream" "bronze" {
  name        = "${var.project}-bronze"
  destination = "iceberg"

  kinesis_source_configuration {
    kinesis_stream_arn = aws_kinesis_stream.changes.arn
    role_arn           = aws_iam_role.firehose.arn
  }

  iceberg_configuration {
    role_arn           = aws_iam_role.firehose.arn
    catalog_arn        = "${local.glue_arn}:catalog"
    append_only        = true # a repeat is kept here and removed in silver
    buffering_interval = 60   # the floor on freshness. Shorter means many tiny files
    buffering_size     = 64
    retry_duration     = 300
    s3_backup_mode     = "FailedDataOnly"

    # No table is named here. The Lambda names one for every record, so one stream fills all eight.
    s3_configuration {
      role_arn            = aws_iam_role.firehose.arn
      bucket_arn          = local.bucket_arn
      error_output_prefix = "errors/!{firehose:error-output-type}/!{timestamp:yyyy/MM/dd}/"
    }

    processing_configuration {
      enabled = true

      processors {
        type = "Lambda"

        parameters {
          parameter_name  = "LambdaArn"
          parameter_value = "${aws_lambda_function.transform.arn}:$LATEST"
        }

        parameters {
          parameter_name  = "BufferIntervalInSeconds"
          parameter_value = "10"
        }
      }
    }

    cloudwatch_logging_options {
      enabled         = true
      log_group_name  = aws_cloudwatch_log_group.firehose.name
      log_stream_name = aws_cloudwatch_log_stream.firehose.name
    }
  }

  depends_on = [aws_iam_role_policy.firehose]
}
