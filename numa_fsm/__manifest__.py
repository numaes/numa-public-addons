{
    'name': 'Numa FSM',
    'version': '18.0.1.1.2',
    'summary': 'Finite State Machine engine for process automation.',
    'description': """
        Visual, graph-first FSM engine for Odoo. Design workflows with states, transitions, and outcomes;
        transition code runs in a controlled environment (see USER_GUIDE.md and docs/TRANSITION_CODE_REFERENCE.md).
        Events are processed asynchronously; timers and global state supported.
    """,
    'author': 'NUMA Extreme Systems',
    'website': 'https://www.numaes.com',
    'license': 'LGPL-3',
    'category': 'Extra Tools',
    'depends': [
        'base',
        'mail',
        'numa_poly',
        'numa_asynch_exec',
        'website',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/fsm_views.xml',
        'views/menu_views.xml',
        'data/fsm_timer_cron.xml',
        'data/ir_cron.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'numa_fsm/static/src/components/fsm_diagram/fsm_diagram.scss',
            'numa_fsm/static/src/components/fsm_diagram/fsm_node.scss',
            'numa_fsm/static/src/components/fsm_diagram/fsm_transition_editor.scss',
            'numa_fsm/static/src/components/fsm_diagram/fsm_state_editor.scss',
            'numa_fsm/static/src/components/fsm_diagram/fsm_node_creator.scss',
            'numa_fsm/static/src/components/fsm_diagram/fsm_diagram.js',
            'numa_fsm/static/src/components/fsm_diagram/fsm_node.js',
            'numa_fsm/static/src/components/fsm_diagram/fsm_transition_editor.js',
            'numa_fsm/static/src/components/fsm_diagram/fsm_state_editor.js',
            'numa_fsm/static/src/components/fsm_diagram/fsm_node_creator.js',
            'numa_fsm/static/src/xml/fsm_diagram.xml',
            'numa_fsm/static/src/xml/fsm_node.xml',
            'numa_fsm/static/src/xml/fsm_transition_editor.xml',
            'numa_fsm/static/src/xml/fsm_state_editor.xml',
            'numa_fsm/static/src/xml/fsm_node_creator.xml',
        ],
    },
    'installable': True,
}
