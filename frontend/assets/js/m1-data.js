/* 仅M1模块的合成数据；真实模式失败时不回退Mock。 */
(function(root) {
  const copy = x => JSON.parse(JSON.stringify(x));

  function memory() {
    // 所有姓名与身份资料均为合成，用于页面展示，不对应实际服务对象。
    const names = ['陈建国', '王秀兰', '李桂芳', '张德明', '刘淑珍', '赵文华', '周玉英', '吴志远', '徐惠芳', '孙国良', '朱秀英', '胡桂兰', '林德成', '郭淑华', '何文忠', '高玉珍', '罗志明', '郑惠兰', '梁国华', '宋美珍', '唐德生', '许秀芳', '韩文清', '冯玉兰', '邓志成', '曹桂英', '彭建华', '曾淑兰', '肖国安', '田惠珍', '董德荣', '袁秀华', '潘文海', '于玉芳', '蒋志忠', '蔡桂珍'];
    const rows = Array.from({
      length: 36
    }, (_, i) => ({
      elder_id: 2001 + i,
      elder_name: names[i],
      id_card_no: `110101${1940+(i*3)%22}01${String(i%27+1).padStart(2,'0')}${String(i+1).padStart(3,'0')}X`,
      birth_date: `${1940+(i*3)%22}-01-${String(i%27+1).padStart(2,'0')}`,
      community_name: i % 2 ? '幸福社区' : '阳光社区',
      address: `${i%2?'幸福社区':'阳光社区'}-合成住宅${i+1}号`,
      guardian_name: '合成监护人',
      guardian_phone: '00000000000',
      is_living_alone: i % 4 === 0,
      is_disabled: i % 5 === 1,
      is_low_income: i % 7 === 2,
      archive_status: i === 34 ? '注销' : i === 35 ? '迁出' : '正常'
    }));
    return {
      async list(p) {
        const list = rows.filter(e => (!p.keyword || (e.elder_name + e.id_card_no).includes(p.keyword)) && (!p.status || e.archive_status === p.status) && (!p.community_name || e.community_name === p.community_name));
        return copy({
          items: list.slice((p.page - 1) * p.page_size, p.page * p.page_size).map(e => ({
            ...e,
            id_card_no: e.id_card_no.slice(0, 3) + '***********' + e.id_card_no.slice(-4),
            address: undefined,
            guardian_phone: null
          })),
          total: list.length,
          page: p.page,
          page_size: p.page_size
        });
      },
      async detail(id) {
        const e = rows.find(e => e.elder_id === id);
        if (!e) throw Error('档案不存在');
        return copy(e);
      },
      async related(id, k) {
        return {
          items: k === 'assessments' ? [{
            assessment_id: id + 100,
            scale_type: 'ADL',
            score: 90,
            ability_level: '能力完好',
            assessment_date: '2029-12-15',
            valid_until: '2030-12-14'
          }] : [{
            plan_id: id + 200,
            service_package_name: '合成照护方案',
            service_frequency: '每月1次',
            start_date: '2030-01-01',
            end_date: '2030-01-31',
            responsible_caregiver_id: null,
            plan_status: '待生效'
          }],
          total: 1,
          page: 1,
          page_size: 20
        };
      },
      async save(id, data) {
        if (!id && rows.some(e => e.id_card_no === data.id_card_no)) throw Error('身份证号重复');
        if (id) {
          const e = rows.find(e => e.elder_id === id);
          if (!e) throw Error('档案不存在');
          Object.assign(e, data);
          return copy(e);
        }
        const e = {
          ...data,
          elder_id: Math.max(...rows.map(x => x.elder_id)) + 1,
          archive_status: '正常'
        };
        rows.push(e);
        return copy(e);
      }
    };
  }

  function remote(request) {
    const call = (p, o = {}) => {
      if (typeof request !== 'function') throw Error('公共API请求封装尚未接入');
      return request(p, o);
    };
    return {
      list: p => call('/api/m1/elders?' + new URLSearchParams(Object.entries(p).filter(([, v]) => v !== ''))),
      detail: id => call('/api/m1/elders/' + id),
      related: (id, k) => call(`/api/m1/elders/${id}/${k}`),
      save: (id, data) => call('/api/m1/elders' + (id ? '/' + id : ''), {
        method: id ? 'PUT' : 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(data)
      })
    };
  }
  root.M1Data = {
    memory,
    remote
  };
})(typeof window === 'undefined' ? globalThis : window);
