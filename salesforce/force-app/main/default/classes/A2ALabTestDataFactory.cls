@IsTest
public class A2ALabTestDataFactory {
    public static Account caseAutomationBypassAccount(String name) {
        // The SDO demo Case-on-create flow runs when this hierarchy setting is
        // true OR the Account's demo batch marker is empty. Keep both false
        // only inside the Apex test transaction; production settings are intact.
        insert new xDO_Tool_ProcessAutomationSwitch__c(
            SetupOwnerId = UserInfo.getUserId(),
            xDO_Tool_ProcessAutomation__c = false
        );
        Account record = new Account(Name = name, analyticsdemo_batch_id__c = 'WS35');
        insert record;
        return record;
    }

    public static List<Account> accounts(Integer count, String prefix) {
        List<Account> records = new List<Account>();
        for (Integer i = 0; i < count; i++) {
            records.add(new Account(Name = prefix + ' ' + i));
        }
        insert records;
        return records;
    }

    public static List<Case> cases(Integer count, Id accountId, String prefix) {
        List<Case> records = new List<Case>();
        for (Integer i = 0; i < count; i++) {
            records.add(new Case(
                AccountId = accountId,
                Subject = prefix + ' ' + i,
                Status = 'New',
                Origin = 'Web',
                Priority = 'Medium'
            ));
        }
        insert records;
        Set<Id> ids = new Set<Id>();
        for (Case record : records) ids.add(record.Id);
        return [SELECT Id, CaseNumber, Subject FROM Case WHERE Id IN :ids];
    }
}
