/** Updates explicitly named fields on one visible Case per request. */
public with sharing class A2ALabUpdateCase {
    private static final Set<String> PRIORITIES = new Set<String>{'Low', 'Medium', 'High', 'Critical'};

    public class Request {
        @InvocableVariable(label='Case Id' description='Case record Id; supply this or Case Number')
        public String caseId;
        @InvocableVariable(label='Case Number' description='Exact Case Number; supply this or Case Id')
        public String caseNumber;
        @InvocableVariable(label='Subject' description='New subject, only when explicitly requested')
        public String subject;
        @InvocableVariable(label='Details' description='New Case description, only when explicitly requested')
        public String details;
        @InvocableVariable(label='Priority' description='Low, Medium, High, or Critical')
        public String priority;
        @InvocableVariable(label='Status' description='New Case status supported by this org')
        public String status;
    }
    public class Response {
        @InvocableVariable(label='Success' description='Whether this Case was updated')
        public Boolean isSuccess;
        @InvocableVariable(label='Case Number' description='Number of the updated Case')
        public String caseNumber;
        @InvocableVariable(label='Case Id' description='Id of the updated Case')
        public String caseId;
        @InvocableVariable(label='Error Message' description='Explanation when no update occurred')
        public String errorMessage;
        @InvocableVariable(label='Error Type' description='Stable failure category')
        public String errorType;
    }

    @InvocableMethod(label='A2ALab: Update Case'
        description='Updates named fields on a specific visible Case after an explicit user request')
    public static List<Response> execute(List<Request> requests) {
        if (requests == null || requests.isEmpty()) return new List<Response>();
        List<Response> results = new List<Response>();
        Set<Id> ids = new Set<Id>();
        Set<String> numbers = new Set<String>();
        for (Request req : requests) {
            Response res = new Response();
            res.isSuccess = false;
            results.add(res);
            validate(req, res);
            if (res.errorType != null) continue;
            if (!String.isBlank(req.caseId)) {
                try {
                    Id value = Id.valueOf(req.caseId.trim());
                    if (value.getSObjectType() != Case.SObjectType) {
                        fail(res, 'VALIDATION_ERROR', 'Case Id is not a Case record Id.');
                    } else {
                        ids.add(value);
                    }
                } catch (Exception e) {
                    fail(res, 'VALIDATION_ERROR', 'Case Id is invalid.');
                }
            } else {
                numbers.add(req.caseNumber.trim());
            }
        }

        Map<Id, Case> byId = new Map<Id, Case>();
        Map<String, List<Case>> byNumber = new Map<String, List<Case>>();
        try {
            if (!ids.isEmpty() || !numbers.isEmpty()) {
                for (Case record : [
                    SELECT Id, CaseNumber FROM Case
                    WHERE Id IN :ids OR CaseNumber IN :numbers
                    WITH USER_MODE
                ]) {
                    byId.put(record.Id, record);
                    if (!byNumber.containsKey(record.CaseNumber)) {
                        byNumber.put(record.CaseNumber, new List<Case>());
                    }
                    byNumber.get(record.CaseNumber).add(record);
                }
            }
        } catch (Exception e) {
            for (Response res : results) {
                if (res.errorType == null) fail(res, 'QUERY_ERROR', 'Case lookup was not permitted.');
            }
            return results;
        }

        List<Case> updates = new List<Case>();
        List<Integer> indexes = new List<Integer>();
        Set<Id> seen = new Set<Id>();
        for (Integer i = 0; i < requests.size(); i++) {
            Response res = results[i];
            if (res.errorType != null) continue;
            Request req = requests[i];
            Case found;
            if (!String.isBlank(req.caseId)) {
                found = byId.get(Id.valueOf(req.caseId.trim()));
            } else {
                List<Case> matches = byNumber.get(req.caseNumber.trim());
                if (matches != null && matches.size() > 1) {
                    fail(res, 'AMBIGUOUS_CASE', 'More than one visible Case has that number.');
                    continue;
                }
                found = matches == null || matches.isEmpty() ? null : matches[0];
            }
            if (found == null) {
                fail(res, 'NOT_FOUND', 'No visible Case matched that identifier.');
                continue;
            }
            if (seen.contains(found.Id)) {
                fail(res, 'DUPLICATE_CASE', 'The same Case appears twice in this request batch.');
                continue;
            }
            seen.add(found.Id);
            Case change = new Case(Id = found.Id);
            if (req.subject != null) change.Subject = req.subject.trim();
            if (req.details != null) change.Description = req.details.trim();
            if (req.priority != null) change.Priority = req.priority.trim();
            if (req.status != null) change.Status = req.status.trim();
            updates.add(change);
            indexes.add(i);
            res.caseId = String.valueOf(found.Id);
            res.caseNumber = found.CaseNumber;
        }
        if (updates.isEmpty()) return results;
        try {
            Database.SaveResult[] saves = Database.update(updates, false, AccessLevel.USER_MODE);
            for (Integer i = 0; i < saves.size(); i++) {
                Response res = results[indexes[i]];
                if (saves[i].isSuccess()) {
                    res.isSuccess = true;
                } else {
                    fail(res, 'DML_ERROR', safe(saves[i].getErrors()[0].getMessage()));
                }
            }
        } catch (Exception e) {
            for (Integer index : indexes) fail(results[index], 'DML_ERROR', safe(e.getMessage()));
        }
        return results;
    }

    private static void validate(Request req, Response res) {
        if (req == null) {
            fail(res, 'VALIDATION_ERROR', 'A Case identifier and changed field are required.');
        } else if (String.isBlank(req.caseId) == String.isBlank(req.caseNumber)) {
            fail(res, 'VALIDATION_ERROR', 'Supply exactly one Case Id or Case Number.');
        } else if (req.subject == null && req.details == null && req.priority == null &&
                   req.status == null) {
            fail(res, 'VALIDATION_ERROR', 'Name at least one Case field to update.');
        } else if (req.subject != null && (String.isBlank(req.subject) ||
                   req.subject.trim().length() > 255)) {
            fail(res, 'VALIDATION_ERROR', 'Subject must contain 1 to 255 characters.');
        } else if (req.details != null && (String.isBlank(req.details) ||
                   req.details.trim().length() > 32000)) {
            fail(res, 'VALIDATION_ERROR', 'Details must contain 1 to 32000 characters.');
        } else if (req.priority != null && !PRIORITIES.contains(req.priority.trim())) {
            fail(res, 'VALIDATION_ERROR', 'Priority must be Low, Medium, High, or Critical.');
        } else if (req.status != null && (String.isBlank(req.status) ||
                   req.status.trim().length() > 80)) {
            fail(res, 'VALIDATION_ERROR', 'Status must contain 1 to 80 characters.');
        }
    }
    private static void fail(Response res, String type, String message) {
        res.isSuccess = false;
        res.errorType = type;
        res.errorMessage = message;
        res.caseId = null;
        res.caseNumber = null;
    }
    private static String safe(String message) {
        String value = String.isBlank(message) ? 'Case update failed.' :
            message.replaceAll('[\\r\\n]+', ' ').trim();
        return value.length() <= 240 ? value : value.substring(0, 240);
    }
}