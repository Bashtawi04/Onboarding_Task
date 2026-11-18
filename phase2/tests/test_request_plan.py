"""Recorded failures plus adversarial outputs at the intent/approval boundary."""
import json
from pathlib import Path
from contextlib import closing
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace

import agent_cli as a
import request_plan as plan
import test_conversation as conversation
from test_conversation import answer, call
from test_independent_actions import ACCOUNT, intent
from peoplehub import core


class RequestPlanTests(TestCase):
    setUp = conversation.ConversationTests.setUp
    count = conversation.ConversationTests.count

    def refused_state(self):
        states = json.loads((Path(__file__).parent / 'fixtures/refused_it_requests.json').read_text(encoding='utf-8'))
        return states[0]

    def setup_review(self):
        self.state = self.refused_state()
        self.state['it_intent_review'] = {
            'person': {'new_hire_id':'NH-2609','full_name_en':'Joselito Reyes'},
            'request': a.user_text(self.state),
        }

    def test_all_three_recorded_failures_create_pending_not_a_write(self):
        states = json.loads((Path(__file__).parent / 'fixtures/refused_it_requests.json').read_text(encoding='utf-8'))
        for index, state in enumerate(states):
            with self.subTest(trace=index):
                self.create.side_effect = [answer('Both are blocked.'), intent('account','laptop')]
                before = self.count('it_requests')
                result = a.run_agent('T'+str(index), state)
                self.assertEqual(result['status'], 'awaiting_approval')
                self.assertEqual(result['pending']['args']['kind'], 'laptop')
                self.assertEqual(self.count('it_requests'), before)
                self.assertEqual(self.create.call_count, (index+1)*2)
                request = self.create.call_args.kwargs
                self.assertEqual(request['tool_choice']['function']['name'],'list_requested_it_items')
                self.assertEqual(len(request['messages']),2)
                payload = json.loads(request['messages'][1]['content'])
                self.assertEqual(payload['request'],a.user_text(state))
                self.assertEqual(set(payload['person']),{'new_hire_id','full_name_en','full_name_ar'})
                self.assertNotIn('Both are blocked.', json.dumps(request))
                self.assertNotIn('CONTRACT_SIGNED', json.dumps(request))

    def test_queued_items_each_pause_and_survive_rejection_and_reload(self):
        self.setup_review()
        self.state['it_intent_review']['request']='Request account, laptop and equipment for Joselito Reyes.'
        with closing(core.connect()) as c:
            c.execute("UPDATE new_hires SET start_date='2026-10-01' WHERE new_hire_id='NH-2609'")
            c.commit()
        before=self.count('it_requests')
        self.create.side_effect=[intent('account','laptop','equipment'),answer('')]
        self.assertEqual(a.run_agent('T',self.state)['pending']['args']['kind'],'laptop')
        self.assertEqual(self.count('it_requests'),before)
        self.state=json.loads(a.state_path('T').read_text())
        result=a.resume('T',self.state,'reject','E1007',{})
        self.assertEqual(result['pending']['args']['kind'],'equipment')
        self.assertEqual(self.count('it_requests'),before)
        self.assertEqual(self.create.call_count,1)  # queue progresses without asking the model
        wrong=a.resume('T',self.state,'approve','E1091',{})
        self.assertEqual(wrong['status'],'awaiting_approval')
        self.assertEqual(self.count('it_requests'),before)
        self.assertEqual(a.resume('T',self.state,'approve','E1007',{})['status'],'done')
        self.assertEqual(self.count('it_requests'),before+1)
        a.resume('T',self.state,'approve','E1007',{})
        self.assertEqual(self.count('it_requests'),before+1)

    def test_queue_rechecks_changed_eligibility(self):
        self.setup_review()
        self.create.side_effect=[intent('account','laptop'),answer('No permitted action remains.')]
        with closing(core.connect()) as c:
            c.execute("UPDATE new_hires SET grade=2 WHERE new_hire_id='NH-2609'")
            c.commit()
        before=self.count('it_requests')
        result=a.run_agent('T',self.state)
        self.assertEqual(result['status'],'done')
        self.assertIn('shared site terminal',result['message'])
        self.assertIsNone(self.state['pending'])
        self.assertEqual(self.count('it_requests'),before)

    def test_model_failure_retains_review_for_resume(self):
        state=self.refused_state()
        self.create.side_effect=[answer('Blocked'), RuntimeError('temporary model failure')]
        self.assertEqual(a.run_agent('T',state)['status'],'error')
        state=json.loads(a.state_path('T').read_text())
        self.assertTrue(state['continuation_due'])
        self.assertIn('it_intent_review',state)
        self.create.side_effect=[intent('account','laptop')]
        self.assertEqual(a.resume('T',state,'approve','E1007',{})['status'],'awaiting_approval')

    def test_bad_extraction_does_not_create_a_partial_queue(self):
        invalid = [
            answer('Laptop is blocked too.'),
            call('list_requested_it_items',{'items':[{'kind':'laptop','evidence':'not in the request'}], 'needs_clarification':False}),
            call('list_requested_it_items',{'items':[{'kind':'laptop','evidence':'laptop','new_hire_id':'NH-2607'}], 'needs_clarification':False}),
            intent('laptop','laptop'),
            call('list_requested_it_items',{'items':[{'kind':'delete','evidence':'laptop'}], 'needs_clarification':False}),
        ]
        for msg in invalid:
            with self.subTest(message=msg):
                self.setup_review()
                self.create.side_effect=[msg]
                before=self.count('it_requests')
                self.assertEqual(a.run_agent('T',self.state)['status'],'error')
                self.assertFalse(self.state.get('queued_it_requests'))
                self.assertIsNone(self.state['pending'])
                self.assertEqual(self.count('it_requests'),before)

    def test_ambiguous_conditional_plan_does_not_propose(self):
        self.setup_review()
        self.state['it_intent_review']['request']='Only request a laptop if his account is ready.'
        self.create.side_effect=[call('list_requested_it_items',{
            'items':[{'kind':'laptop','evidence':'laptop'}], 'needs_clarification':True}),answer('Please clarify the condition.')]
        before=self.count('it_requests')
        self.assertEqual(a.run_agent('T',self.state)['status'],'done')
        self.assertIsNone(self.state['pending'])
        self.assertEqual(self.count('it_requests'),before)

    def test_empty_plan_does_not_create_sibling_actions(self):
        self.setup_review()
        self.create.side_effect=[intent(),answer('No other IT work requested.')]
        self.assertEqual(a.run_agent('T',self.state)['status'],'done')
        self.assertFalse(self.state['queued_it_requests'])
        self.assertIsNone(self.state['pending'])

    def test_queue_can_check_account_after_a_refused_laptop(self):
        self.setup_review()
        self.state['refused_actions']=[['create_it_request','NH-2609','laptop']]
        with closing(core.connect()) as c:
            c.execute("UPDATE onboarding_tasks SET status='Done' WHERE new_hire_id='NH-2609' AND task_code='CONTRACT_SIGNED'")
            c.commit()
        self.create.side_effect=[intent('laptop','account')]
        result=a.run_agent('T',self.state)
        self.assertEqual(result['status'],'awaiting_approval')
        self.assertEqual(result['pending']['args']['kind'],'account')

    def test_access_denied_stops_and_discards_remaining_queue(self):
        self.setup_review()
        self.state.pop('it_intent_review')
        self.state['queued_it_requests']=[
            {'new_hire_id':'NH-2609','kind':'laptop','note':''},
            {'new_hire_id':'NH-2609','kind':'equipment','note':''},
        ]
        with patch.object(a,'prepare_proposal',return_value=(None,{'error':'ERR_FORBIDDEN','message':'Access denied.'})) as check:
            self.assertIn('Access refused',a.run_agent('T',self.state)['message'])
        self.assertEqual(check.call_count,1)
        self.assertFalse(self.state.get('queued_it_requests'))
        self.create.assert_not_called()

    def test_new_user_turn_clears_old_plan(self):
        self.setup_review()
        self.state['it_request_plans']=[{'new_hire_id':'NH-2609'}]
        self.state['queued_it_requests']=[{'new_hire_id':'NH-2609','kind':'laptop','note':''}]
        a.save('T',self.state)
        self.create.side_effect=[answer('Today is Friday.')]
        options=SimpleNamespace(command='say',thread='T',user=None,message='What day is it?')
        self.assertEqual(a.dispatch(options)['status'],'done')
        saved=json.loads(a.state_path('T').read_text())
        self.assertFalse(saved.get('queued_it_requests'))
        self.assertNotIn('it_intent_review',saved)
        self.assertNotIn('it_request_plans',saved)

    def test_other_hire_uses_api_identity_and_same_approval_path(self):
        self.state['messages'][-1]['content']='Request an account and laptop for Lina Khoury.'
        with closing(core.connect()) as c:
            c.execute("UPDATE onboarding_tasks SET status='Blocked' WHERE new_hire_id='NH-2607' AND task_code='CONTRACT_SIGNED'")
            c.commit()
        args={**ACCOUNT,'new_hire_id':'NH-2607'}
        self.create.side_effect=[call('propose_it_request',args),answer('Blocked'),intent('account','laptop')]
        result=a.run_agent('T',self.state)
        self.assertEqual(result['pending']['args']['new_hire_id'],'NH-2607')
        self.assertEqual(result['pending']['args']['kind'],'laptop')
        self.assertEqual(result['pending']['approvers'][0],'E1091')

    def test_review_obeys_iteration_limit_and_can_resume_saved_work(self):
        state=self.refused_state()
        self.create.side_effect=[call('get_today',{},'day'+str(i)) for i in range(7)]+[answer('Blocked')]
        self.assertEqual(a.run_agent('T',state)['status'],'error')
        self.assertEqual(self.create.call_count,8)
        state=json.loads(a.state_path('T').read_text())
        self.assertTrue(state['continuation_due'])
        self.assertIn('it_intent_review',state)
        self.create.side_effect=[intent('account','laptop')]
        self.assertEqual(a.resume('T',state,'approve','E1007',{})['status'],'awaiting_approval')
