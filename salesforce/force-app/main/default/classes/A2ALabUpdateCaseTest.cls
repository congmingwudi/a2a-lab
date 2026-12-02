@IsTest
private class A2ALabUpdateCaseTest {
    private static Case createCase() {
        Account account = A2ALabTestDataFactory.caseAutomationBypassAccount(
            'A2ALab Update Customer');
        return A2ALabTestDataFactory.cases(1, account.Id, 'A2ALab Update Case')[0];
    }

    @IsTest
    static void updatesOnlyNamedFieldsByCaseNumber() {
        Case original = createCase();
        A2ALabUpdateCase.Request request = new A2ALabUpdateCase.Request();
        request.caseNumber = original.CaseNumber;
        request.priority = 'High';
        Test.startTest();
        List<A2ALabUpdateCase.Response> result =
            A2ALabUpdateCase.execute(new List<A2ALabUpdateCase.Request>{request});
        Test.stopTest();
        Assert.areEqual(1, result.size(), 'One result per request');
        Assert.isTrue(result[0].isSuccess, 'Visible Case update should succeed');
        Assert.areEqual(original.CaseNumber, result[0].caseNumber, 'Case number is returned');
        Case updated = [SELECT Subject, Priority FROM Case WHERE Id = :original.Id];
        Assert.areEqual('High', updated.Priority, 'Named field changed');
        Assert.areEqual(original.Subject, updated.Subject, 'Unnamed field stayed intact');
    }

    @IsTest
    static void rejectsMissingTargetAndNoChangedFields() {
        A2ALabUpdateCase.Request missing = new A2ALabUpdateCase.Request();
        missing.caseNumber = '9999999999';
        missing.priority = 'High';
        A2ALabUpdateCase.Request empty = new A2ALabUpdateCase.Request();
        empty.caseNumber = '1234567890';
        Test.startTest();
        List<A2ALabUpdateCase.Response> result = A2ALabUpdateCase.execute(
            new List<A2ALabUpdateCase.Request>{missing, empty});
        Test.stopTest();
        Assert.areEqual('NOT_FOUND', result[0].errorType, 'Unknown Case is rejected');
        Assert.areEqual('VALIDATION_ERROR', result[1].errorType, 'No-op update is rejected');
        Assert.areEqual(null, result[0].caseId, 'Failure reveals no Case id');
    }

    @IsTest
    static void rejectsInvalidPriorityAndDuplicateTarget() {
        Case original = createCase();
        A2ALabUpdateCase.Request invalid = new A2ALabUpdateCase.Request();
        invalid.caseNumber = original.CaseNumber;
        invalid.priority = 'Urgent';
        A2ALabUpdateCase.Request first = new A2ALabUpdateCase.Request();
        first.caseNumber = original.CaseNumber;
        first.priority = 'High';
        A2ALabUpdateCase.Request duplicate = new A2ALabUpdateCase.Request();
        duplicate.caseId = String.valueOf(original.Id);
        duplicate.priority = 'Low';
        Test.startTest();
        List<A2ALabUpdateCase.Response> result = A2ALabUpdateCase.execute(
            new List<A2ALabUpdateCase.Request>{invalid, first, duplicate});
        Test.stopTest();
        Assert.areEqual('VALIDATION_ERROR', result[0].errorType, 'Invalid priority rejected');
        Assert.isTrue(result[1].isSuccess, 'First valid update succeeds');
        Assert.areEqual('DUPLICATE_CASE', result[2].errorType, 'Duplicate target is rejected');
    }

    @IsTest
    static void updatesBulkCasesWithoutPerRowQueries() {
        Account account = A2ALabTestDataFactory.caseAutomationBypassAccount(
            'A2ALab Bulk Update Customer');
        List<Case> records = A2ALabTestDataFactory.cases(251, account.Id, 'A2ALab Bulk Update');
        List<A2ALabUpdateCase.Request> requests = new List<A2ALabUpdateCase.Request>();
        for (Case record : records) {
            A2ALabUpdateCase.Request req = new A2ALabUpdateCase.Request();
            req.caseId = String.valueOf(record.Id);
            req.priority = 'High';
            requests.add(req);
        }
        Test.startTest();
        List<A2ALabUpdateCase.Response> result = A2ALabUpdateCase.execute(requests);
        Test.stopTest();
        Assert.areEqual(records.size(), result.size(), 'Bulk result cardinality');
        for (A2ALabUpdateCase.Response response : result) {
            Assert.isTrue(response.isSuccess, 'Every visible Case should update');
        }
        Assert.areEqual(records.size(), [SELECT COUNT() FROM Case WHERE AccountId = :account.Id
            AND Priority = 'High'], 'All Cases were updated');
    }
}
