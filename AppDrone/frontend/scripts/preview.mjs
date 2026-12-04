import {chromium} from 'playwright';
const browser=await chromium.launch({channel:'chrome',headless:true});
try {
  const page=await browser.newPage({viewport:{width:1440,height:1100}});
  page.on('pageerror',e=>process.stderr.write(e.message+'\n'));
  await page.goto('http://localhost:8080');
  await page.getByRole('button',{name:'Administrateur',exact:true}).click();
  await page.getByRole('button',{name:'Se connecter',exact:true}).click();
  await page.getByRole('heading',{name:'Bonjour, Lina'}).waitFor();
  await page.screenshot({path:'../docs/dashboard-desktop.png',fullPage:true});
  process.stdout.write(await page.title()+'\n');
  const mobile=await browser.newPage({viewport:{width:390,height:844}});
  await mobile.goto('http://localhost:8080');
  await mobile.getByRole('button',{name:'Client',exact:true}).click();
  await mobile.getByRole('button',{name:'Se connecter',exact:true}).click();
  await mobile.getByRole('heading',{name:/Bonjour, Yasmine/}).waitFor();
  await mobile.screenshot({path:'../docs/dashboard-mobile.png',fullPage:false});
} finally {await browser.close();}
