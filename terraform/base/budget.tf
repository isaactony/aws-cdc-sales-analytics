# Counts everything on the account, not only this project. A cost tag takes a day to work and misses what came
# before it, so the wider number is the safer one.
resource "aws_budgets_budget" "project" {
  name         = "${var.project}-project-limit"
  budget_type  = "COST"
  time_unit    = "MONTHLY"
  limit_amount = tostring(var.budget_limit)
  limit_unit   = "USD"

  dynamic "notification" {
    for_each = toset([for amount in var.budget_alerts : tostring(amount)])

    content {
      comparison_operator        = "GREATER_THAN"
      notification_type          = "ACTUAL"
      threshold                  = tonumber(notification.value)
      threshold_type             = "ABSOLUTE_VALUE"
      subscriber_email_addresses = [var.alert_email]
    }
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    notification_type          = "FORECASTED"
    threshold                  = var.budget_limit
    threshold_type             = "ABSOLUTE_VALUE"
    subscriber_email_addresses = [var.alert_email]
  }
}
