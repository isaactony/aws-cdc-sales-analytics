# One role for each job, and each can touch only the things it needs.
locals {
  # Which service may use a role. The account condition stops another customer's service from borrowing it.
  # Lambda does not send it, and AWS does not document it for the regional DMS name, so those two go without.
  trust = { for name, service in {
    dms        = "dms.amazonaws.com"
    dms_secret = "dms.${var.region}.amazonaws.com" # DMS reads secrets as its regional self
    lambda     = "lambda.amazonaws.com"
    firehose   = "firehose.amazonaws.com"
    scheduler  = "scheduler.amazonaws.com"
    } : name => jsonencode({
      Version = "2012-10-17"
      Statement = [merge(
        { Effect = "Allow", Principal = { Service = service }, Action = "sts:AssumeRole" },
        contains(["lambda", "dms_secret"], name) ? {} : {
          Condition = { StringEquals = { "aws:SourceAccount" = local.account } }
        },
      )]
  }) }
}

resource "aws_iam_role" "dms_secret" {
  name               = "${var.project}-dms-secret"
  assume_role_policy = local.trust["dms_secret"]
}

resource "aws_iam_role_policy" "dms_secret" {
  name = "read-one-secret"
  role = aws_iam_role.dms_secret.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
      Resource = aws_secretsmanager_secret.dms.arn
    }]
  })
}

resource "aws_iam_role" "dms_stream" {
  name               = "${var.project}-dms-stream"
  assume_role_policy = local.trust["dms"]
}

resource "aws_iam_role_policy" "dms_stream" {
  name = "write-one-stream"
  role = aws_iam_role.dms_stream.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["kinesis:DescribeStream", "kinesis:PutRecord", "kinesis:PutRecords"]
      Resource = aws_kinesis_stream.changes.arn
    }]
  })
}

resource "aws_iam_role" "transform" {
  name               = "${var.project}-transform"
  assume_role_policy = local.trust["lambda"]
}

resource "aws_iam_role_policy" "transform" {
  name = "write-its-own-logs"
  role = aws_iam_role.transform.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.transform.arn}:*"
    }]
  })
}

resource "aws_iam_role" "firehose" {
  name               = "${var.project}-firehose"
  assume_role_policy = local.trust["firehose"]
}

resource "aws_iam_role_policy" "firehose" {
  name = "stream-to-bronze"
  role = aws_iam_role.firehose.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ReadTheStream"
        Effect   = "Allow"
        Action   = ["kinesis:DescribeStream", "kinesis:GetShardIterator", "kinesis:GetRecords", "kinesis:ListShards"]
        Resource = aws_kinesis_stream.changes.arn
      },
      {
        Sid      = "CallTheTransform"
        Effect   = "Allow"
        Action   = ["lambda:InvokeFunction", "lambda:GetFunctionConfiguration"]
        Resource = "${aws_lambda_function.transform.arn}:*"
      },
      {
        Sid    = "CommitToBronzeTables"
        Effect = "Allow"
        Action = ["glue:GetDatabase", "glue:GetTable", "glue:UpdateTable"]
        Resource = [
          "${local.glue_arn}:catalog",
          "${local.glue_arn}:database/${local.database}",
          "${local.glue_arn}:table/${local.database}/*",
        ]
      },
      {
        Sid      = "SeeTheBucket"
        Effect   = "Allow"
        Action   = ["s3:GetBucketLocation", "s3:ListBucket", "s3:ListBucketMultipartUploads"]
        Resource = local.bucket_arn
      },
      {
        Sid      = "WriteBronzeAndErrors"
        Effect   = "Allow"
        Action   = ["s3:AbortMultipartUpload", "s3:GetObject", "s3:PutObject"]
        Resource = ["${local.bucket_arn}/warehouse/${local.database}/*", "${local.bucket_arn}/errors/*"]
      },
      {
        Sid      = "WriteItsLog"
        Effect   = "Allow"
        Action   = "logs:PutLogEvents"
        Resource = "${aws_cloudwatch_log_group.firehose.arn}:log-stream:*"
      },
    ]
  })
}

resource "aws_iam_role" "reminder" {
  name               = "${var.project}-reminder"
  assume_role_policy = local.trust["scheduler"]
}

resource "aws_iam_role_policy" "reminder" {
  name = "send-one-email"
  role = aws_iam_role.reminder.id

  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sns:Publish", Resource = local.alerts }]
  })
}
