# Plans against a pretend AWS. Needs no account and costs nothing.
mock_provider "aws" {}

variables {
  alert_email = "someone@example.com"
}

run "budget_warns_early" {
  command = plan

  assert {
    condition     = aws_budgets_budget.project.limit_amount == "10"
    error_message = "The project must stay under $10."
  }

  assert {
    condition = toset([
      for n in aws_budgets_budget.project.notification : n.threshold if n.notification_type == "ACTUAL"
    ]) == toset([3, 5, 8])
    error_message = "Emails must go out at $3, $5 and $8."
  }
}

run "lake_is_private_and_clean" {
  command = plan

  assert {
    condition = alltrue([
      aws_s3_bucket_public_access_block.lake.block_public_acls,
      aws_s3_bucket_public_access_block.lake.block_public_policy,
      aws_s3_bucket_public_access_block.lake.ignore_public_acls,
      aws_s3_bucket_public_access_block.lake.restrict_public_buckets,
    ])
    error_message = "The bucket must refuse all public access."
  }

  assert {
    condition     = aws_s3_bucket.lake.force_destroy && aws_athena_workgroup.analytics.force_destroy
    error_message = "Destroy must leave nothing behind."
  }

  assert {
    condition = alltrue([
      for r in aws_s3_bucket_lifecycle_configuration.lake.rule :
      length(r.expiration) == 0 || contains(["athena-results/", "errors/"], try(r.filter[0].prefix, ""))
    ])
    error_message = "Only results and errors may expire. Expiring table files breaks Iceberg."
  }
}

run "athena_cannot_run_away" {
  command = plan

  assert {
    condition = (
      aws_athena_workgroup.analytics.configuration[0].bytes_scanned_cutoff_per_query <= 500000000
      && aws_athena_workgroup.analytics.configuration[0].enforce_workgroup_configuration
    )
    error_message = "Every query must stop at 500 MB, whatever the client asks for."
  }
}

run "bad_email_is_refused" {
  command = plan

  variables {
    alert_email = "not-an-email"
  }

  expect_failures = [var.alert_email]
}
