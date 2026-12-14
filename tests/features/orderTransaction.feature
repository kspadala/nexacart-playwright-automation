@bdd @regression
Feature: Order Transaction
    Tests related to NexaCart order transactions

  @smoke
  Scenario Outline: Verify order success message shown in the order details page
    Given place the item order for <user_key>
    And the user is on landing page
    When I login to portal as <user_key>
    And navigate to orders page
    And select the orderId
    Then order message is successfully displayed
    Examples:
      | user_key       |
      | demo_customer  |
      | alex_customer  |
